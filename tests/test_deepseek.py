"""DeepSeek launch configuration, ownership, and real optional runtime checks."""
import http.server
from contextlib import redirect_stdout
import io
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

from local_harness.config import RuntimeConfig
from local_harness.deepseek_launch import launch, launch_patch
from local_harness.executables import default_deepseek_executable
from local_harness.inference_state import _records
from local_harness.model_catalog import HarnessModelCatalog
from local_harness.models import ModelManager
from test_models import Backend, FakeAdapter, instance, model
from local_harness.state import browser_server_lease, FrontendBusyError

def fixture_manager(config):
    backend = Backend([model('fixture', display_name='Fixture Model', loaded_instances=[instance('fixture')]),
                       model('other', display_name='Other Model'), model('embedding', type='embedding')])
    return ModelManager(config, backend, FakeAdapter(backend))


class DeepSeekTests(unittest.TestCase):
    def test_loaded_catalog_overrides_cached_client_choice_without_saving_it(self):
        from local_harness.model_selection import save_active_selection, read_active_selection
        from local_harness.state import prepare_state_directory
        with tempfile.TemporaryDirectory() as directory:
            config = RuntimeConfig(state_dir=directory, model='fixture')
            prepare_state_directory(directory)
            save_active_selection(config, 'global-instance', 'global-key')
            def relay_for(selected, **kwargs):
                self.assertEqual(selected.model, 'client-instance')
                from dataclasses import replace
                selected = replace(selected, model='fixture')
                catalog = HarnessModelCatalog(selected, fixture_manager(selected).inventory(selected.model))
                from unittest.mock import Mock
                return Mock(endpoint='http://127.0.0.1:123/v1', catalog=catalog)
            def child(args, env):
                rows = json.loads(Path(args[args.index('--patch') + 1]).read_text())
                selected = next(row for row in rows if row['id'] == 'agent-default-model')
                self.assertEqual(selected['config']['model'], 'fixture')
                return 0
            with patch('local_harness.deepseek_launch.executable_version', return_value=(sys.executable, 'fixture')), patch(
                    'local_harness.deepseek_launch.patch_runtime', return_value=Path(directory)), patch(
                    'local_harness.deepseek_launch.ModelRelay', side_effect=relay_for), patch(
                    'local_harness.deepseek_launch.run_child', side_effect=child):
                self.assertEqual(launch(config, web=False, prompt='hi', model_override='client-instance'), 0)
            self.assertEqual(read_active_selection(config)['identifier'], 'global-instance')

    def test_profile_has_fixed_local_model_no_retry_or_deadline(self):
        config=RuntimeConfig(model='model"\\name')
        catalog=HarnessModelCatalog(config, fixture_manager(config).inventory(config.model))
        rows={r['id']:r for r in launch_patch(config,'http://127.0.0.1:123/v1',web=True,catalog=catalog) if 'id' in r}
        provider=rows['llm-pi-ai']['config']['providers']['qode-local']
        self.assertIn(config.model, [m['id'] for m in provider['models']])
        self.assertEqual(provider['timeoutMs'],0)
        self.assertEqual(provider['streamIdleTimeoutMs'],0)
        self.assertEqual(provider['retryPolicy']['maxRetries'],0)
        self.assertEqual(rows['agent-default-model']['config']['provider'],'qode-local')
        self.assertNotIn('tool-fs',rows)
        # In-memory operator/test configs must never read personal saved defaults.
        overlay = launch_patch(config, 'http://127.0.0.1:123/v1', web=False, catalog=catalog)
        thread = next(entry for row in overlay for entry in row.get('insert', [])
                      if entry['id'] == 'qode-thread-settings')['config']
        self.assertEqual(thread['path'], '')

    def test_model_override_retains_config_source_and_does_not_persist_environment_defaults(self):
        from local_harness.config import save_settings
        from local_harness.model_selection import selected_config, save_active_selection
        from local_harness.state import prepare_state_directory
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'custom.json'
            save_settings(RuntimeConfig(state_dir=str(Path(directory) / 'state'), model='fixture',
                                        context_tokens=32768), path)
            with patch.dict(os.environ, {'LOCAL_LLM_CONTEXT_TOKENS': '65536'}):
                config = RuntimeConfig.from_env(path)
                prepare_state_directory(config.state_dir)
                save_active_selection(config, 'fixture', 'fixture')
                self.assertEqual(selected_config(config)._source_path, str(path))
                catalog = HarnessModelCatalog(config, fixture_manager(config).inventory(config.model))
                rows = launch_patch(config, 'http://127.0.0.1:123/v1', web=False, catalog=catalog)
                thread = next(entry for row in rows for entry in row.get('insert', [])
                              if entry['id'] == 'qode-thread-settings')['config']
                self.assertEqual(thread['defaults']['context_tokens'], 32768)
                self.assertEqual(thread['overrides']['context_tokens'], 65536)

    def test_web_lease_prevents_second_launch_before_relay(self):
        with tempfile.TemporaryDirectory() as d:
            c=RuntimeConfig(state_dir=d)
            with browser_server_lease(d), patch('local_harness.deepseek_launch.executable_version',return_value=('dsh','fixture')), patch('local_harness.deepseek_launch.patch_runtime',return_value=Path(d)), patch('local_harness.deepseek_launch.ModelRelay') as relay:
                with self.assertRaises(FrontendBusyError): launch(c)
                relay.assert_not_called()

    def test_transient_patch_is_private_and_removed_after_child_failure(self):
        with tempfile.TemporaryDirectory() as d:
            c=RuntimeConfig(state_dir=d)
            def child(args,env):
                p=Path(args[args.index('--patch')+1]);self.assertEqual(p.stat().st_mode & 0o777,0o600)
                self.assertEqual(env['DSH_HOME'],str(Path(d)/'deepseek'))
                self.assertEqual(env['DSH_TELEMETRY_DISABLED'],'1')
                self.assertEqual(args[-2:],['--','hi; $(touch should-not-exist)'])
                raise OSError('child failed')
            with patch('local_harness.deepseek_launch.executable_version',return_value=(sys.executable,'fixture')), patch('local_harness.deepseek_launch.patch_runtime',return_value=Path(d)), patch('local_harness.deepseek_launch.ModelRelay') as relay, patch('local_harness.deepseek_launch.run_child',side_effect=child):
                relay.return_value.endpoint='http://127.0.0.1:123/v1'
                relay.return_value.catalog=HarnessModelCatalog(c, fixture_manager(c).inventory(c.model))
                with self.assertRaises(OSError): launch(c,web=False,prompt='hi; $(touch should-not-exist)')
                relay.return_value.close.assert_called_once()
            self.assertEqual(list((Path(d)/'deepseek').glob('launch-*')),[])

@unittest.skipUnless(os.environ.get('QODE_TEST_DEEPSEEK')=='1','set QODE_TEST_DEEPSEEK=1 for installed-runtime checks')
class NativeDeepSeekTests(unittest.TestCase):
    def test_shared_switch_reaches_idle_terminal_and_preserves_native_history(self):
        from local_harness.terminal_chat import run_terminal
        requests = []
        class Handler(http.server.BaseHTTPRequestHandler):
            def log_message(self, *args): pass
            def do_POST(self):
                data = json.loads(self.rfile.read(int(self.headers['Content-Length'])))
                requests.append(data)
                self.send_response(200)
                self.send_header('Content-Type', 'text/event-stream')
                self.end_headers()
                for delta, finish in [({'role': 'assistant', 'content': 'TERMINAL_OK'}, None), ({}, 'stop')]:
                    event = {'id': 'test', 'object': 'chat.completion.chunk', 'created': 1,
                             'model': data['model'], 'choices': [{'index': 0, 'delta': delta, 'finish_reason': finish}]}
                    self.wfile.write(('data: ' + json.dumps(event) + '\n\n').encode())
                self.wfile.write(b'data: [DONE]\n\n')
                self.wfile.flush()
        server = http.server.ThreadingHTTPServer(('127.0.0.1', 0), Handler)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        with tempfile.TemporaryDirectory() as d:
            config = RuntimeConfig(state_dir=str(Path(d) / 'state'), executable=default_deepseek_executable(), model='fixture',
                                   endpoint=f'http://127.0.0.1:{server.server_port}/v1',
                                   model_profiles={'fixture': {'max_output_tokens': 2048, 'temperature': .2},
                                                   'other': {'max_output_tokens': 1024, 'temperature': .3}})
            from local_harness.config import save_settings
            save_settings(config, Path(d) / 'config.json')
            config = RuntimeConfig.from_env(Path(d) / 'config.json')
            manager = fixture_manager(config)
            commands = iter(['Remember TERMINAL_ALPHA. Reply TERMINAL_OK.', 'Repeat the marker.', '/exit'])
            def answer(_):
                command = next(commands)
                if command == 'Repeat the marker.':
                    manager.backend.models[0]['loaded_instances'] = []
                    manager.backend.models[1]['loaded_instances'] = [instance('other-instance')]
                return command
            with patch('local_harness.model_relay.ModelManager', return_value=manager), patch(
                    'local_harness.model_picker.ModelManager', return_value=manager), redirect_stdout(io.StringIO()) as output:
                self.assertEqual(run_terminal(config, ask=answer), 0)
            self.assertEqual(len(requests), 2, output.getvalue())
            self.assertEqual([request['model'] for request in requests], ['fixture', 'other-instance'])
            self.assertEqual([request['max_tokens'] for request in requests], [2048, 2048])
            self.assertEqual([request['temperature'] for request in requests], [.2, .2])
            self.assertIn('TERMINAL_ALPHA', json.dumps(requests[-1]['messages']))
            self.assertEqual(output.getvalue().count('TERMINAL_OK'), 2)
            self.assertEqual(len(list((Path(config.state_dir) / 'deepseek/sessions').rglob('session.v*.jsonl*'))), 1)
            self.assertEqual(_records(config.state_dir), [])

    def test_streaming_and_resume_through_real_headless(self):
        requests=[]
        class Handler(http.server.BaseHTTPRequestHandler):
            def log_message(self,*a): pass
            def do_POST(self):
                data=json.loads(self.rfile.read(int(self.headers['Content-Length'])));requests.append(data)
                self.send_response(200);self.send_header('Content-Type','text/event-stream');self.end_headers()
                for delta,finish in [({'role':'assistant','content':'FIXTURE_OK'},None),({},'stop')]:
                    event={'id':'test','object':'chat.completion.chunk','created':1,'model':data['model'],'choices':[{'index':0,'delta':delta,'finish_reason':finish}]}
                    # Split events to exercise incremental parsing in the real client.
                    body=('data: '+json.dumps(event)+'\n\n').encode()
                    self.wfile.write(body[:13]);self.wfile.flush();time.sleep(.01);self.wfile.write(body[13:])
                self.wfile.write(b'data: [DONE]\n\n');self.wfile.flush()
        server=http.server.ThreadingHTTPServer(('127.0.0.1',0),Handler)
        threading.Thread(target=server.serve_forever,daemon=True).start()
        try:
            with tempfile.TemporaryDirectory() as d:
                c=RuntimeConfig(state_dir=d,executable=default_deepseek_executable(),model='fixture',endpoint=f'http://127.0.0.1:{server.server_port}/v1')
                with patch('local_harness.model_relay.ModelManager', return_value=fixture_manager(c)):
                    self.assertEqual(launch(c,web=False,prompt='Remember marker ALPHA. Reply FIXTURE_OK without tools.'),0)
                    logs=list((Path(d)/'deepseek/sessions').rglob('session.v*.jsonl*'))
                    self.assertTrue(logs)
                    session=logs[0].parent.name
                    self.assertEqual(launch(c,web=False,session_id=session,prompt='Repeat the previous marker without tools.'),0)
                self.assertEqual(len(requests),2)
                self.assertIn('ALPHA',json.dumps(requests[-1]['messages']))
                self.assertTrue(requests[0]['tools'])
                self.assertEqual(requests[0]['max_tokens'],4096)
                self.assertEqual(_records(d),[])
        finally:
            server.shutdown();server.server_close()

    def test_native_tool_result_roundtrip(self):
        requests=[]
        with tempfile.TemporaryDirectory() as d:
            fixture=Path(d)/'read-me.txt';fixture.write_text('QODE_TOOL_SECRET')
            class Handler(http.server.BaseHTTPRequestHandler):
                def log_message(self,*a): pass
                def do_POST(self):
                    data=json.loads(self.rfile.read(int(self.headers['Content-Length'])));requests.append(data)
                    if len(requests)==1:
                        delta={'role':'assistant','tool_calls':[{'index':0,'id':'call_fixture','type':'function','function':{'name':'read','arguments':json.dumps({'file_path':str(fixture)})}}]};finish='tool_calls'
                    else: delta={'role':'assistant','content':'QODE_TOOL_SECRET'};finish='stop'
                    self.send_response(200);self.send_header('Content-Type','text/event-stream');self.end_headers()
                    for chunk,reason in [(delta,None),({},finish)]:
                        event={'id':'test','object':'chat.completion.chunk','created':1,'model':data['model'],'choices':[{'index':0,'delta':chunk,'finish_reason':reason}]}
                        self.wfile.write(('data: '+json.dumps(event)+'\n\n').encode())
                    self.wfile.write(b'data: [DONE]\n\n');self.wfile.flush()
            server=http.server.ThreadingHTTPServer(('127.0.0.1',0),Handler)
            threading.Thread(target=server.serve_forever,daemon=True).start()
            try:
                c=RuntimeConfig(state_dir=str(Path(d)/'state'),executable=default_deepseek_executable(),model='fixture',endpoint=f'http://127.0.0.1:{server.server_port}/v1')
                with patch('local_harness.model_relay.ModelManager', return_value=fixture_manager(c)):
                    self.assertEqual(launch(c,web=False,prompt=f'Read {fixture}. Return the contents.'),0)
                self.assertEqual(len(requests),2)
                outputs=[m for m in requests[1]['messages'] if m['role']=='tool']
                self.assertIn('QODE_TOOL_SECRET',json.dumps(outputs))
            finally: server.shutdown();server.server_close()

    def test_native_interruption_preserves_uncertain_reservation(self):
        accepted=threading.Event();release=threading.Event()
        class Handler(http.server.BaseHTTPRequestHandler):
            def log_message(self,*a): pass
            def do_POST(self):
                self.rfile.read(int(self.headers['Content-Length']))
                accepted.set();release.wait(10)
        server=http.server.ThreadingHTTPServer(('127.0.0.1',0),Handler)
        threading.Thread(target=server.serve_forever,daemon=True).start()
        def interrupt():
            if accepted.wait(10):
                time.sleep(.1);os.kill(os.getpid(),signal.SIGINT)
        worker=threading.Thread(target=interrupt);worker.start()
        try:
            with tempfile.TemporaryDirectory() as d:
                c=RuntimeConfig(state_dir=d,executable=default_deepseek_executable(),model='fixture',endpoint=f'http://127.0.0.1:{server.server_port}/v1')
                with patch('local_harness.model_relay.ModelManager', return_value=fixture_manager(c)):
                    launch(c,web=False,prompt='Reply with a long answer.')
                self.assertTrue(accepted.is_set())
                records=_records(d)
                self.assertEqual(len(records),1)
                self.assertEqual(records[0]['phase'],'unknown')
        finally:
            release.set();worker.join(11);server.shutdown();server.server_close()

    def test_terminal_refuses_write_after_rejected_approval(self):
        from local_harness.terminal_chat import run_terminal
        requests = []
        with tempfile.TemporaryDirectory() as d:
            target = Path(d) / 'denied-write.txt'
            class Handler(http.server.BaseHTTPRequestHandler):
                def log_message(self, *args): pass
                def do_POST(self):
                    data = json.loads(self.rfile.read(int(self.headers['Content-Length'])))
                    requests.append(data)
                    if len(requests) == 1:
                        delta = {'role': 'assistant', 'tool_calls': [{'index': 0, 'id': 'find-write',
                            'type': 'function', 'function': {'name': 'search_tools', 'arguments': '{"query":"write"}'}}]}
                        finish = 'tool_calls'
                    elif len(requests) <= 3:
                        arguments = {'file_path': str(target), 'content': 'SHOULD_NOT_EXIST'}
                        if len(requests) == 3:
                            arguments.update(sandbox_permissions='workspace-write', justification='Fixture retry of denied write')
                        delta = {'role': 'assistant', 'tool_calls': [{'index': 0, 'id': 'call_denied',
                                 'type': 'function', 'function': {'name': 'write', 'arguments': json.dumps(
                                     arguments)}}]}
                        finish = 'tool_calls'
                    else:
                        delta = {'role': 'assistant', 'content': 'Write was denied.'}
                        finish = 'stop'
                    self.send_response(200)
                    self.send_header('Content-Type', 'text/event-stream')
                    self.end_headers()
                    for chunk, reason in [(delta, None), ({}, finish)]:
                        event = {'id': 'test', 'object': 'chat.completion.chunk', 'created': 1,
                                 'model': data['model'], 'choices': [{'index': 0, 'delta': chunk, 'finish_reason': reason}]}
                        self.wfile.write(('data: ' + json.dumps(event) + '\n\n').encode())
                    self.wfile.write(b'data: [DONE]\n\n')
                    self.wfile.flush()
            server = http.server.ThreadingHTTPServer(('127.0.0.1', 0), Handler)
            threading.Thread(target=server.serve_forever, daemon=True).start()
            self.addCleanup(server.server_close)
            self.addCleanup(server.shutdown)
            config = RuntimeConfig(state_dir=str(Path(d) / 'state'), executable=default_deepseek_executable(),
                                   model='fixture', endpoint=f'http://127.0.0.1:{server.server_port}/v1')
            commands = iter(['Try the requested write.', '1', '/exit'])
            with patch.dict(os.environ, {'DSH_PERMISSION_MODE': 'read-only'}), patch(
                    'local_harness.model_relay.ModelManager', return_value=fixture_manager(config)), redirect_stdout(io.StringIO()) as output:
                self.assertEqual(run_terminal(config, ask=lambda _: next(commands)), 0)
            self.assertFalse(target.exists())
            self.assertEqual(len(requests), 4, output.getvalue())
            self.assertIn('Tool: write', output.getvalue())
            self.assertIn('write: error', output.getvalue())
            self.assertIn('approval', output.getvalue().lower())

    def test_authenticated_web_page_and_graceful_shutdown(self):
        import http.cookiejar
        import re
        import socket
        import urllib.request
        from local_harness.config import save_settings
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            with socket.socket() as sock:
                sock.bind(('127.0.0.1',0));port=sock.getsockname()[1]
            browser_model_requests = []
            retrieval_requests = []
            retrieval_fetches = []
            extended_research_requests = []
            release_progress = threading.Event()
            release_checkpoint = threading.Event()
            def mode_marker(payload):
                # Native web can append user-role context after the submitted
                # message. Match the latest explicit fixture marker in history.
                markers = ('DISCOVERY_MODE_lazy', 'DISCOVERY_MODE_eager',
                           'CATALOG_MODE_auto', 'CATALOG_MODE_coding', 'CATALOG_MODE_general',
                           'REASONING_MODE_budget', 'REASONING_MODE_off', 'REASONING_MODE_auto')
                return next((marker for message in reversed(payload['messages'])
                             for marker in markers if marker in json.dumps(message)), None)
            plan_requests, release_plan = [], threading.Event()
            self.addCleanup(release_plan.set)
            class InventoryHandler(http.server.BaseHTTPRequestHandler):
                def log_message(self,*a): pass
                def do_GET(self):
                    if self.path.startswith('/retrieval-failure'):
                        retrieval_fetches.append(self.path)
                        self.send_response(403); self.send_header('Content-Type', 'text/html'); self.end_headers()
                        self.wfile.write(b'<title>Access Denied</title><p>' + b'Blocked fixture text. ' * 1000 + b'</p>')
                        return
                    if self.path == '/progress-release':
                        release_progress.set()
                        self.send_response(200); self.end_headers(); return
                    if self.path == '/checkpoint-release':
                        release_checkpoint.set()
                        self.send_response(200); self.end_headers(); return
                    if self.path == '/research-plan-release':
                        release_plan.set()
                        self.send_response(200); self.end_headers(); return
                    if self.path == '/browser-fixture':
                        self.send_response(200); self.send_header('Content-Type', 'text/html'); self.end_headers()
                        self.wfile.write(b'<title>Panel Fixture</title><h1>EMBEDDED_BROWSER_FIXTURE</h1><input aria-label="Test field"><button onclick="document.querySelector(\'h1\').textContent=\'CLICKED_FIXTURE\'+document.querySelector(\'input\').value">Change heading</button>')
                        return
                    body=json.dumps({'models': inventory_models}).encode()
                    self.send_response(200);self.send_header('Content-Type','application/json');self.end_headers();self.wfile.write(body)
                def do_POST(self):
                    payload = json.loads(self.rfile.read(int(self.headers['Content-Length'])))
                    browser_model_requests.append(payload)
                    # Native clock snapshots are user-role context appended
                    # after the prompt. Dispatch this fake provider by the
                    # actual fixture prompt, not the clock reading.
                    latest_user = next((m for m in reversed(payload['messages']) if m['role'] == 'user'
                                        and not str(m.get('content', '')).startswith('Time sampled while preparing turn ')), {})
                    live_progress = 'QODE_LIVE_PROGRESS_FIXTURE' in json.dumps(latest_user)
                    live_answer = live_progress and any(m.get('tool_call_id') == 'live-source' for m in payload['messages'])
                    research_plan = 'QODE_RESEARCH_PLAN_FIXTURE' in json.dumps(latest_user)
                    if research_plan:
                        plan_requests.append(payload)
                        step = len(plan_requests)
                        source = 'https://example.test/schedule'
                        if step == 1:
                            name, arguments = 'web_fetch', {'url': source}
                        elif step in (2, 3):
                            name = 'update_research_plan'
                            supported = {'evidence': {'quote': 'PAGE SOURCE FIXTURE', 'url': source}}
                            arguments = {'items': [
                                {'id': 'schedule', 'question': 'Verify the published schedule',
                                 'status': 'in_progress' if step == 2 else 'supported',
                                 **(supported if step == 3 else {})},
                                {'id': 'comparison', 'question': 'Compare the two publication dates',
                                 'status': 'pending' if step == 2 else 'unresolved'}]}
                        if step < 4:
                            delta, finish = {'role': 'assistant', 'tool_calls': [{'index': 0,
                                'id': f'research-plan-{step}', 'type': 'function',
                                'function': {'name': name, 'arguments': json.dumps(arguments)}}]}, 'tool_calls'
                        else:
                            delta, finish = {'role': 'assistant', 'content': 'RESEARCH_PLAN_DONE'}, 'stop'
                    elif 'QODE_EXTENDED_RESEARCH_FIXTURE' in json.dumps(latest_user):
                        extended_research_requests.append(payload)
                        step = len(extended_research_requests)
                        if step <= 14:
                            arguments = json.dumps({'url': f'https://example.test/research-docs/{step}'})
                            delta, finish = {'role': 'assistant', 'tool_calls': [{'index': 0,
                                'id': f'research-document-{step}', 'type': 'function',
                                'function': {'name': 'web_fetch', 'arguments': arguments}}]}, 'tool_calls'
                        else:
                            delta, finish = {'role': 'assistant', 'content': 'EXTENDED_RESEARCH_DONE'}, 'stop'
                    elif 'QODE_RETRIEVAL_LOOP_FIXTURE' in json.dumps(latest_user):
                        retrieval_requests.append(payload)
                        if len(retrieval_requests) == 4:
                            return self.send_error(500, 'Controlled research provider failure')
                        url = f'http://127.0.0.1:{self.server.server_port}/retrieval-failure?attempt={len(retrieval_requests)}'
                        delta, finish = {'role': 'assistant', 'tool_calls': [{'index': 0,
                            'id': f'retrieval-{len(retrieval_requests)}', 'type': 'function',
                            'function': {'name': 'browser', 'arguments': json.dumps({'action': 'open', 'url': url})}}]}, 'tool_calls'
                    elif live_answer:
                        delta, finish = {'role': 'assistant', 'content': 'DELAYED_BROWSER_PREFIX'}, 'stop'
                    elif live_progress:
                        delta, finish = {'role': 'assistant', 'tool_calls': [{'index': 0, 'id': 'live-source', 'type': 'function',
                            'function': {'name': 'web_fetch', 'arguments': '{"url":"https://example.test/schedule"}'}}]}, 'tool_calls'
                    elif len(browser_model_requests) == 1:
                        delta, finish = {'role': 'assistant', 'tool_calls': [{'index': 0, 'id': 'search-source', 'type': 'function',
                            'function': {'name': 'web_search', 'arguments': '{"queries":["basketball today"]}'}}]}, 'tool_calls'
                    elif len(browser_model_requests) == 2:
                        delta, finish = {'role': 'assistant', 'tool_calls': [{'index': 0, 'id': 'fetch-source', 'type': 'function',
                            'function': {'name': 'web_fetch', 'arguments': '{"url":"https://example.test/schedule"}'}}]}, 'tool_calls'
                    elif len(browser_model_requests) == 3:
                        delta, finish = {'role': 'assistant', 'tool_calls': [{'index': 0, 'id': 'load-browser', 'type': 'function',
                            'function': {'name': 'search_tools', 'arguments': '{"query":"browser"}'}}]}, 'tool_calls'
                    elif len(browser_model_requests) == 4:
                        delta, finish = {'role': 'assistant', 'tool_calls': [{'index': 0, 'id': 'web-browser', 'type': 'function',
                            'function': {'name': 'browser', 'arguments': '{"action":"open","headless":true}'}}]}, 'tool_calls'
                    else:
                        marker = mode_marker(payload)
                        delta, finish = {'role': 'assistant', 'content': 'DONE_' + marker if marker else 'BROWSER_WEB_DONE'}, 'stop'
                    self.send_response(200); self.send_header('Content-Type','text/event-stream'); self.end_headers()
                    chunks = [(delta, None)]
                    if len(browser_model_requests) == 1 or live_progress or 'QODE_RETRIEVAL_LOOP_FIXTURE' in json.dumps(latest_user):
                        chunks.insert(0, ({'role': 'assistant', 'reasoning_content':
                            'Checking the fixture schedule.\n\nI will verify the source.'}, None))
                    if live_progress and not live_answer:
                        chunks.insert(1, ({'content': 'I’ll check the schedule before I report it.'}, None))
                    if live_answer: chunks.append(({'content': ' DELAYED_BROWSER_SUFFIX'}, None))
                    chunks.append(({}, finish))
                    for data, reason in chunks:
                        if live_progress and not live_answer and data is delta:
                            release_checkpoint.wait(45)
                        if research_plan and step == 3 and data is delta:
                            release_plan.wait(45)
                        if live_answer and data.get('content') == ' DELAYED_BROWSER_SUFFIX':
                            release_progress.wait(45)
                        event = {'id':'fixture', 'object':'chat.completion.chunk', 'created':1, 'model':payload['model'],
                            'choices':[{'index':0, 'delta':data, 'finish_reason':reason}]}
                        self.wfile.write(('data: '+json.dumps(event)+'\n\n').encode())
                        self.wfile.flush()
                    self.wfile.write(b'data: [DONE]\n\n'); self.wfile.flush()
            inventory_models = [model('fixture', display_name='Fixture Model', loaded_instances=[instance('fixture')]),
                                model('other', display_name='Other Model')]
            inventory_models[0]['loaded_instances'][0]['config']['reasoning_budget_message'] = ''
            inventory=http.server.ThreadingHTTPServer(('127.0.0.1',0),InventoryHandler)
            threading.Thread(target=inventory.serve_forever,daemon=True).start()
            self.addCleanup(inventory.server_close)
            self.addCleanup(inventory.shutdown)
            config=RuntimeConfig(state_dir=str(root/'state'),executable=default_deepseek_executable(),model='fixture',
                                 endpoint=f'http://127.0.0.1:{inventory.server_port}/v1')
            save_settings(config,root/'config.json')
            opener=urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
            with (root/'web.log').open('w') as log:
                isolated_env = os.environ.copy()
                if os.environ.get('QODE_TEST_BROWSER') == '1':
                    from local_harness.browser import executable
                    browser_executable = executable()
                    wrapper = root/'chrome-wrapper'
                    wrapper.write_text('#!' + sys.executable + '\nimport os,sys\nos.environ["HOME"]=' + repr(str(Path.home())) +
                        '\nos.execv(' + repr(browser_executable) + ', [' + repr(browser_executable) + ']+sys.argv[1:])\n')
                    wrapper.chmod(0o700)
                    (root/'home').mkdir(); (root/'workspace').mkdir()
                    isolated_env.update(HOME=str(root/'home'), QODE_BROWSER_EXECUTABLE=str(wrapper),
                        XDG_DATA_HOME=os.environ.get('XDG_DATA_HOME', str(Path.home()/'.local/share')))
                command = [str(Path(__file__).resolve().parents[1]/'qode'),'web','--foreground','--config',str(root/'config.json'),'--port',str(port),'--no-open']
                if os.environ.get('QODE_TEST_BROWSER') == '1':
                    isolated_env['PYTHONPATH'] = str(Path(__file__).parent) + os.pathsep + str(Path(__file__).parents[1])
                    program = '''import sys
from unittest.mock import patch
from local_harness.config import RuntimeConfig
from local_harness.deepseek_launch import launch, launch_patch
from pathlib import Path
from test_models import Backend, FakeAdapter
from local_harness.models import ModelManager
import json, urllib.request
config = RuntimeConfig.from_env(sys.argv[1])
class LiveFixture(Backend):
    def request(self, path, body=None):
        with urllib.request.urlopen(config.endpoint.removesuffix('/v1') + '/api/v1/models') as response:
            self.models = json.load(response)['models']
        return super().request(path, body)
backend = LiveFixture([])
def overlay(*args, **kwargs):
    return launch_patch(*args, **kwargs) + [
        {'id': 'web', 'config': {'searchProvider': 'qode-bing-rss', 'fetchProvider': 'qode-fixture-http'}},
        {'insert': [{'id': 'fixture-web-search', 'name': str(Path.cwd()/'tests/fixtures/search_provider.mjs')}]}]
with patch('local_harness.model_relay.ModelManager', return_value=ModelManager(config, backend, FakeAdapter(backend))), \
     patch('local_harness.deepseek_launch.launch_patch', side_effect=overlay):
    raise SystemExit(launch(config, web=True, port=int(sys.argv[2]), no_open=True))
'''
                    command = [sys.executable, '-c', program, str(root/'config.json'), str(port)]
                process=subprocess.Popen(command,stdout=log,stderr=log,env=isolated_env)
                try:
                    end=time.monotonic()+25
                    while time.monotonic()<end and process.poll() is None:
                        match=re.search(r'http://127.0.0.1:\d+/\?token=\S+', (root/'web.log').read_text())
                        if match:
                            with opener.open(match.group(0),timeout=2) as response:
                                self.assertEqual(response.status,200)
                                self.assertIn(b'<html',response.read().lower())
                            break
                        time.sleep(.1)
                    else:self.fail('DeepSeek web did not announce readiness: ' + (root/'web.log').read_text()[-4000:])
                    api = f'http://127.0.0.1:{port}/api/qode/model-settings'
                    def settings_request(data, client=opener, origin=None):
                        headers = {'Content-Type': 'application/json'}
                        if origin:
                            headers['Origin'] = origin
                        request = urllib.request.Request(api, data=json.dumps(data).encode(), headers=headers)
                        try:
                            with client.open(request, timeout=5) as response:
                                return json.load(response)
                        except urllib.error.HTTPError as error:
                            if error.code == 404:
                                self.fail('Settings route missing: ' + (root/'web.log').read_text()[-5000:])
                            raise
                    from urllib.error import HTTPError
                    status_url = f'http://127.0.0.1:{port}/api/qode/model-state'
                    progress_url = f'http://127.0.0.1:{port}/api/qode/task-progress?session_id=missing'
                    with self.assertRaises(HTTPError) as progress_unauth:
                        urllib.request.urlopen(progress_url, timeout=5)
                    self.assertIn(progress_unauth.exception.code, (401, 403))
                    with opener.open(progress_url, timeout=5) as response:
                        self.assertEqual(json.load(response), {'phase': 'idle'})
                        self.assertEqual(response.headers.get('Cache-Control'), 'no-store')
                    with self.assertRaises(HTTPError) as invalid_progress:
                        opener.open(progress_url.replace('missing', '..'), timeout=5)
                    self.assertEqual(invalid_progress.exception.code, 400)
                    with self.assertRaises(HTTPError):
                        urllib.request.urlopen(status_url, timeout=5)
                    with opener.open(status_url, timeout=5) as response:
                        self.assertEqual(json.load(response)['model']['id'], 'fixture')
                    inventory_models[0]['loaded_instances'] = []
                    inventory_models[1]['loaded_instances'] = [instance('other-instance')]
                    time.sleep(.25)
                    with opener.open(status_url, timeout=5) as response:
                        current = json.load(response)
                        self.assertEqual(current['model']['id'], 'other-instance')
                        self.assertEqual(current['model']['name'], 'Other Model (Q4_K_M)')
                    inventory_models[1]['loaded_instances'] = []
                    time.sleep(.25)
                    with opener.open(status_url, timeout=5) as response:
                        self.assertIsNone(json.load(response)['model'])
                    with self.assertRaises(HTTPError) as unauthenticated:
                        settings_request({'action': 'read', 'key': 'fixture'}, urllib.request.build_opener())
                    self.assertIn(unauthenticated.exception.code, (401, 403))
                    with self.assertRaises(HTTPError) as cross_origin:
                        settings_request({'action': 'read', 'key': 'fixture'}, origin='http://untrusted.example')
                    self.assertEqual(cross_origin.exception.code, 403)
                    record = settings_request({'action': 'read', 'key': 'fixture'})
                    self.assertNotIn(['reasoning_budget_tokens'], [field['path'] for field in record['fields']])
                    browser_api = f'http://127.0.0.1:{port}/api/qode/browser'
                    def browser_request(client=opener, origin=None):
                        headers = {'Content-Type': 'application/json'}
                        if origin: headers['Origin'] = origin
                        request = urllib.request.Request(browser_api, data=b'{"action":"status"}', headers=headers)
                        with client.open(request, timeout=5) as response: return json.load(response)
                    self.assertFalse(browser_request()['running'])
                    with self.assertRaises(HTTPError) as browser_unauth:
                        browser_request(urllib.request.build_opener())
                    self.assertIn(browser_unauth.exception.code, (401, 403))
                    with self.assertRaises(HTTPError) as browser_origin:
                        browser_request(origin='http://untrusted.example')
                    self.assertEqual(browser_origin.exception.code, 403)
                    inventory_models[0]['loaded_instances'] = [instance('fixture')]
                    inventory_models[0]['loaded_instances'][0]['config']['reasoning_budget_message'] = ''
                    time.sleep(.25)
                    if os.environ.get('QODE_TEST_BROWSER') == '1':
                        from local_harness.browser import executable, runtime_directory
                        from local_harness.executables import linux_node
                        subprocess.run([linux_node('node'), str(Path(__file__).parent/'browser_ui.mjs')], input=json.dumps({
                            'url': match.group(0), 'package': str(runtime_directory()/'package.json'),
                            'executable': executable(), 'profile': str(root/'viewer-profile'),
                            'workspace': str(root/'workspace'),
                            'site': f'http://127.0.0.1:{inventory.server_port}/browser-fixture',
                            'progressControl': f'http://127.0.0.1:{inventory.server_port}/progress-release',
                            'checkpointControl': f'http://127.0.0.1:{inventory.server_port}/checkpoint-release',
                            'researchPlanControl': f'http://127.0.0.1:{inventory.server_port}/research-plan-release',
                        }), text=True, check=True, timeout=90)
                        self.assertTrue(browser_model_requests)
                        self.assertEqual(len(retrieval_requests), 4)
                        self.assertEqual(len(retrieval_fetches), 3)
                        preview = next(m['content'] for m in reversed(retrieval_requests[1]['messages']) if m['role'] == 'tool')
                        self.assertLess(len(preview), 12000)
                        self.assertIn('Full formatted result stored at:', preview)
                        self.assertIn('[Qode research feedback]', json.dumps(retrieval_requests[2]['messages']))
                        self.assertEqual(len(extended_research_requests), 15)
                        self.assertEqual(len(plan_requests), 4)
                        final_request = extended_research_requests[-1]['messages']
                        documents = [message['content'] for message in final_request
                                     if message.get('tool_call_id', '').startswith('research-document-')]
                        self.assertEqual(len(documents), 14)
                        for index, content in enumerate(documents, 1):
                            self.assertIn(f'RESEARCH_DOCUMENT_{index}', content)
                        self.assertNotIn('browser', [tool['function']['name'] for tool in browser_model_requests[0]['tools']])
                        self.assertIn('web_search', [tool['function']['name'] for tool in browser_model_requests[0]['tools']])
                        self.assertIn('web_fetch', [tool['function']['name'] for tool in browser_model_requests[0]['tools']])
                        self.assertEqual({tool['function']['name'] for tool in browser_model_requests[0]['tools']},
                                         {'read', 'skill', 'web_search', 'web_fetch', 'load_tools', 'search_tools',
                                          'bash', 'edit', 'write', 'glob', 'grep', 'working_directory'})
                        self.assertNotIn('Use present when', browser_model_requests[0]['messages'][0]['content'])
                        self.assertIn('SEARCH_SOURCE_FIXTURE', json.dumps(browser_model_requests[1]['messages']))
                        self.assertIn('PAGE SOURCE FIXTURE', json.dumps(browser_model_requests[2]['messages']))
                        self.assertIn('browser', [tool['function']['name'] for tool in browser_model_requests[3]['tools']])
                        def request_for(marker):
                            matching = [request for request in browser_model_requests if mode_marker(request) == marker]
                            self.assertEqual(len(matching), 1, marker)
                            return {tool['function']['name'] for tool in matching[0]['tools']}
                        for marker, effort, budget in [('budget', 'medium', 64), ('off', 'none', None), ('auto', None, None)]:
                            requests = [request for request in browser_model_requests
                                        if mode_marker(request) == 'REASONING_MODE_' + marker]
                            self.assertEqual(len(requests), 1)
                            self.assertEqual(requests[0].get('reasoning_effort'), effort)
                            self.assertEqual(requests[0].get('thinking_budget_tokens'), budget)
                        self.assertIn('workflow', request_for('DISCOVERY_MODE_eager'))
                        self.assertNotIn('load_tools', request_for('DISCOVERY_MODE_eager'))
                        self.assertNotIn('workflow', request_for('DISCOVERY_MODE_lazy'))
                        self.assertIn('load_tools', request_for('DISCOVERY_MODE_lazy'))
                        coding = request_for('CATALOG_MODE_coding')
                        general = request_for('CATALOG_MODE_general')
                        auto = request_for('CATALOG_MODE_auto')
                        self.assertTrue({'bash', 'edit', 'write', 'glob', 'grep', 'working_directory'} <= auto)
                        self.assertNotIn('job_list', auto)
                        self.assertNotIn('workflow', auto)
                        self.assertTrue({'bash', 'edit', 'write', 'glob', 'grep', 'job_output'} <= coding)
                        self.assertTrue({'bash', 'edit', 'write', 'glob', 'grep', 'job_output'}.isdisjoint(general))
                        self.assertTrue({'load_tools', 'search_tools', 'read'} <= coding & general)
                    self.assertEqual(record['settings']['context_tokens'], 32768)
                    record['settings']['context_tokens'] = 65536
                    record['settings']['model_load_options'] = {'gpu': {'ratio': .08}, 'maxParallelPredictions': 4}
                    saved = settings_request({'action': 'save', 'key': 'fixture', 'settings': record['settings'], 'revision': record['revision']})
                    self.assertEqual(saved['settings']['context_tokens'], 65536)
                    from local_harness.config import saved_settings
                    self.assertEqual(saved_settings(root/'config.json').model_profiles['fixture']['context_tokens'], 65536)
                    with self.assertRaises(HTTPError) as stale:
                        settings_request({'action': 'save', 'key': 'fixture', 'settings': record['settings'], 'revision': record['revision']})
                    self.assertEqual(stale.exception.code, 400)
                    from local_harness.coordination import model_access
                    with model_access(config.state_dir,exclusive=True): pass
                finally:
                    if os.environ.get('QODE_TEST_BROWSER') == '1':
                        from local_harness.browser import request as browser_control
                        from local_harness.executables import linux_node
                        browser_control(config.state_dir, linux_node('node'), {'action': 'stop'})
                    process.send_signal(signal.SIGTERM)
                    try: process.wait(timeout=15)
                    except subprocess.TimeoutExpired:
                        process.kill();process.wait();self.fail('DeepSeek web cleanup timed out')
                self.assertEqual(list((root/'state/deepseek').glob('launch-*')),[])

    def test_upstream_failure_is_not_retried(self):
        requests=[]
        class Handler(http.server.BaseHTTPRequestHandler):
            def log_message(self,*a): pass
            def do_POST(self):
                requests.append(self.rfile.read(int(self.headers['Content-Length'])))
                body=b'{"error":{"message":"fixture failure","type":"server_error"}}'
                self.send_response(500);self.send_header('Content-Type','application/json');self.send_header('Content-Length',str(len(body)));self.end_headers();self.wfile.write(body)
        server=http.server.ThreadingHTTPServer(('127.0.0.1',0),Handler)
        threading.Thread(target=server.serve_forever,daemon=True).start()
        try:
            with tempfile.TemporaryDirectory() as d:
                c=RuntimeConfig(state_dir=d,executable=default_deepseek_executable(),model='fixture',endpoint=f'http://127.0.0.1:{server.server_port}/v1')
                with patch('local_harness.model_relay.ModelManager', return_value=fixture_manager(c)):
                    self.assertNotEqual(launch(c,web=False,prompt='Say hello.'),0)
                self.assertEqual(len(requests),1)
                self.assertEqual(_records(d),[])
        finally:server.shutdown();server.server_close()
