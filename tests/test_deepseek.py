"""DeepSeek launch configuration, ownership, and real optional runtime checks."""
import http.server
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
    def test_profile_has_fixed_local_model_no_retry_or_deadline(self):
        config=RuntimeConfig(model='model"\\name')
        catalog=HarnessModelCatalog(config, fixture_manager(config).inventory(config.model))
        rows={r['id']:r for r in launch_patch(config,'http://127.0.0.1:123/v1',web=True,catalog=catalog)}
        provider=rows['llm-pi-ai']['config']['providers']['qode-local']
        self.assertIn(config.model, [m['id'] for m in provider['models']])
        self.assertEqual(provider['timeoutMs'],0)
        self.assertEqual(provider['streamIdleTimeoutMs'],0)
        self.assertEqual(provider['retryPolicy']['maxRetries'],0)
        self.assertEqual(rows['agent-default-model']['config']['provider'],'qode-local')
        self.assertNotIn('tool-fs',rows)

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
            class InventoryHandler(http.server.BaseHTTPRequestHandler):
                def log_message(self,*a): pass
                def do_GET(self):
                    body=json.dumps({'models': [model('fixture', display_name='Fixture Model', loaded_instances=[instance('fixture')]),
                                                model('other', display_name='Other Model')]}).encode()
                    self.send_response(200);self.send_header('Content-Type','application/json');self.end_headers();self.wfile.write(body)
            inventory=http.server.ThreadingHTTPServer(('127.0.0.1',0),InventoryHandler)
            threading.Thread(target=inventory.serve_forever,daemon=True).start()
            self.addCleanup(inventory.server_close)
            self.addCleanup(inventory.shutdown)
            config=RuntimeConfig(state_dir=str(root/'state'),executable=default_deepseek_executable(),model='fixture',
                                 endpoint=f'http://127.0.0.1:{inventory.server_port}/v1')
            save_settings(config,root/'config.json')
            opener=urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
            with (root/'web.log').open('w') as log:
                process=subprocess.Popen([str(Path(__file__).resolve().parents[1]/'qode'),'web','--config',str(root/'config.json'),'--port',str(port),'--no-open'],stdout=log,stderr=log)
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
                    else:self.fail('DeepSeek web did not announce readiness')
                    from local_harness.coordination import model_access
                    with model_access(config.state_dir,exclusive=True): pass
                finally:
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
