"""Read-only skill requirements and native registry inspection, with temporary state."""
import json
import importlib.util
import http.server
from datetime import datetime, timedelta, timezone
import os
from pathlib import Path
import shutil
import subprocess
import re
import signal
import socket
import sys
import tempfile
import threading
import time
import types
import unittest
import urllib.error
import urllib.request
from unittest.mock import Mock, patch

from local_harness.config import RuntimeConfig
from local_harness.executables import default_deepseek_executable
from local_harness.skill_preflight import (check_skill, evaluate_skill, evaluate_skill_list,
                                          format_skill_check, format_skill_list, list_skills)

ROOT = Path(__file__).resolve().parents[1]


def skill(directory, declaration=None):
    result = {'name': 'sample', 'description': 'Controlled fixture', 'source': 'project-agents',
              'provider': 'filesystem', 'path': str(directory / 'SKILL.md'),
              'resourceBase': {'kind': 'directory', 'path': str(directory)},
              'invocation': {'modelInvocable': True, 'userInvocable': False},
              'content': 'NEVER_RETAIN_THIS_BODY'}
    if declaration is not None:
        result['metadata'] = {'qode_preflight': declaration}
    return result


class SkillPreflightTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)

    def test_missing_metadata_and_omitted_groups_remain_undeclared(self):
        result = evaluate_skill(skill(self.root))
        self.assertEqual(result['status'], 'limited')
        self.assertEqual(result['checks'][-1]['status'], 'undeclared')
        self.assertEqual(result['checks'][0]['status'], 'disabled')
        result = evaluate_skill(skill(self.root, {'version': 1, 'executables': []}))
        self.assertEqual([row['kind'] for row in result['checks'] if row['status'] == 'undeclared'],
                         ['files', 'tools', 'capabilities'])
        self.assertNotIn('NEVER_RETAIN_THIS_BODY', json.dumps(result))
        self.assertIn('filesystem-only', format_skill_check(result))
        self.assertIn('Runtime, plugin, remote and preset-scoped', format_skill_check(result))

    def test_list_keeps_native_winners_invocation_and_unchecked_coverage_without_bodies(self):
        definition = skill(self.root, {'version': 1, 'executables': ['missing'], 'files': ['missing']})
        observed = {'skills': [definition], 'complete': True, 'discovered_count': 1, 'truncated': False}
        with patch('local_harness.skill_preflight.shutil.which', side_effect=AssertionError('No dependency checks')):
            result = evaluate_skill_list(observed)
        self.assertEqual(result['schema'], 'qode.skill-list')
        self.assertEqual(result['status'], 'listed')
        self.assertEqual(result['skills'][0]['prerequisites'], 'unchecked')
        self.assertFalse(result['skills'][0]['invocation']['userInvocable'])
        self.assertFalse(result['coverage']['definitions_loaded'])
        self.assertNotIn('NEVER_RETAIN_THIS_BODY', json.dumps(result))
        self.assertNotIn('metadata', result['skills'][0])
        self.assertIn('prerequisites unchecked', format_skill_list(result))
        self.assertIn('Runtime, plugin, remote and preset-scoped', format_skill_list(result))
        limited = evaluate_skill_list({**observed, 'complete': False, 'discovered_count': 2, 'truncated': True}, mode='native-session')
        self.assertEqual(limited['status'], 'limited')
        self.assertIn('List truncated', format_skill_list(limited))
        for mutation in ({'skills': [definition, definition], 'discovered_count': 2},
                         {'discovered_count': True}, {'truncated': True},
                         {'skills': [{**definition, 'description': 'x' * 1001}]}):
            with self.subTest(mutation=mutation), self.assertRaises(ValueError):
                evaluate_skill_list({**observed, **mutation})

    def test_dependency_observations_never_execute_helpers_or_executables(self):
        helper = self.root / 'helper.sh'
        helper.write_text('touch NEVER_CREATED\nexit 99\n')
        helper.chmod(0o700)
        declaration = {'version': 1, 'executables': ['present', 'missing'],
                       'files': ['helper.sh', 'missing.py'], 'tools': [], 'capabilities': []}
        with patch('local_harness.skill_preflight.shutil.which', side_effect=lambda name: '/controlled/bin/present' if name == 'present' else None), \
                patch('local_harness.skill_preflight.subprocess.run', side_effect=AssertionError('No processes belong in requirement checks')):
            result = evaluate_skill(skill(self.root, declaration))
        self.assertEqual(result['status'], 'blocked')
        self.assertEqual([row['status'] for row in result['checks'][2:6]], ['found', 'missing', 'found', 'missing'])
        self.assertFalse((self.root / 'NEVER_CREATED').exists())
        self.assertFalse(result['coverage']['skill_scripts_executed'])
        self.assertEqual(result['coverage']['model_requests'], 0)

    def test_deferred_tools_are_distinct_from_missing_and_unobserved(self):
        definition = skill(self.root, {'version': 1, 'executables': [], 'files': [],
                                      'tools': ['read', 'bash', 'absent'], 'capabilities': []})
        result = evaluate_skill(definition, mode='native-session', tools={
            'registered': ['read', 'bash'], 'admitted': ['read'], 'basis': 'last-admitted-native-request'})
        rows = [row for row in result['checks'] if row['kind'] == 'tools']
        self.assertEqual([row['status'] for row in rows], ['available', 'deferred', 'missing'])
        result = evaluate_skill(definition, tools={'registered': ['read', 'bash'], 'admitted': None})
        self.assertEqual([row['status'] for row in result['checks'] if row['kind'] == 'tools'],
                         ['registered', 'registered', 'missing'])
        result = evaluate_skill(definition)
        self.assertEqual([row['status'] for row in result['checks'] if row['kind'] == 'tools'],
                         ['not-inspected'] * 3)
        result = evaluate_skill(definition, tools={'registered': ['read', 'bash', 'run_code'],
            'admitted': ['run_code'], 'basis': 'native-ptc-transport'})
        self.assertEqual([row['status'] for row in result['checks'] if row['kind'] == 'tools'],
                         ['registered', 'registered', 'missing'])

    def test_invalid_declarations_and_helper_symlinks_do_not_escape_the_skill(self):
        invalid = [{'version': True}, {'version': 2}, {'version': 1, 'automatic': True},
                   {'version': 1, 'executables': ['bash -c unsafe']},
                   {'version': 1, 'executables': ['/bin/bash']},
                   {'version': 1, 'tools': ['read\nwrite']},
                   {'version': 1, 'files': ['../private']},
                   {'version': 1, 'files': ['/private']},
                   {'version': 1, 'files': ['same', 'same']},
                   {'version': 1, 'tools': ['x'] * 65}]
        for declaration in invalid:
            with self.subTest(declaration=declaration):
                self.assertEqual(evaluate_skill(skill(self.root, declaration))['status'], 'invalid-metadata')
        (self.root / 'escape').symlink_to(self.root.parent / 'outside')
        result = evaluate_skill(skill(self.root, {'version': 1, 'files': ['escape']}))
        self.assertEqual(next(row for row in result['checks'] if row.get('name') == 'escape')['status'], 'invalid')

    def test_remote_resource_base_is_not_treated_as_a_local_directory(self):
        definition = skill(self.root, {'version': 1, 'files': ['helper.py']})
        definition['resourceBase'] = {'kind': 'url', 'url': 'https://example.invalid/skill/'}
        result = evaluate_skill(definition)
        self.assertEqual(next(row for row in result['checks'] if row.get('name') == 'helper.py')['status'], 'not-inspected')

    def test_capability_report_reader_owns_validation_and_freshness(self):
        reader = types.ModuleType('local_harness.capability_reports')
        reader.read_report = Mock(return_value={'validated': True})
        reader.validate_capability_id = lambda value: value
        reader.capability_evidence = Mock(side_effect=lambda report, cap, **kwargs: {
            'capability_id': cap, 'status': {'old': 'stale', 'good': 'passed', 'bad': 'failed'}[cap],
            'reason': 'Evaluator-owned decision', 'tested_at': '2026-11-11T00:00:00Z'})
        definition = skill(self.root, {'version': 1, 'executables': [], 'files': [], 'tools': [],
                                      'capabilities': ['old', 'good', 'bad']})
        with patch.dict('sys.modules', {'local_harness.capability_reports': reader}):
            result = evaluate_skill(definition, report_path='/explicit/report.json')
            rows = [row for row in result['checks'] if row['kind'] == 'capabilities']
            self.assertEqual([row['status'] for row in rows], ['stale', 'not-tested', 'failed'])
            self.assertEqual(rows[1]['recorded_status'], 'passed')
            identity = {'model_key': 'fixture', 'runtime_version': '0.2.1-rc.5', 'profile': {}, 'load_settings': {}}
            result = evaluate_skill(definition, report_path='/explicit/report.json', identity=identity)
            self.assertEqual([row['status'] for row in result['checks'] if row['kind'] == 'capabilities'],
                             ['stale', 'passed', 'failed'])
            reader.capability_evidence.assert_called_with({'validated': True}, 'bad', identity=identity)
        self.assertEqual(reader.read_report.call_count, 2)

    @unittest.skipUnless(importlib.util.find_spec('local_harness.capability_reports'), 'requires evaluator report reader')
    def test_actual_evaluator_reports_do_not_transfer_capability_between_profiles(self):
        identity = {'model_key': 'fixture', 'model_instance_id': 'instance-a',
                    'runtime_version': '0.2.1-rc.5', 'profile': {'context_tokens': 8192},
                    'load_settings': {'contextLength': 8192}}
        report = {'schema': 'qode.capability-report', 'version': 1,
                  'created_at': datetime.now(timezone.utc).isoformat(), 'suite': 'core', 'surface': 'terminal',
                  'identity': identity, 'cases': [{'id': 'held-out-arithmetic', 'capability_id': 'arithmetic',
                    'status': 'passed', 'dimensions': {key: 'passed' for key in
                     ('correctness', 'formatting', 'permissions', 'completion', 'infrastructure')}, 'diagnostics': []}]}
        path = self.root / 'report.json'
        path.write_text(json.dumps(report))
        definition = skill(self.root, {'version': 1, 'executables': [], 'files': [], 'tools': [],
                                      'capabilities': ['arithmetic']})
        current = {key: value for key, value in identity.items() if key != 'model_instance_id'}
        checked = evaluate_skill(definition, report_path=path, identity=current)
        self.assertEqual(checked['checks'][-1]['status'], 'passed')
        stale = evaluate_skill(definition, report_path=path, identity={**current, 'profile': {'context_tokens': 16384}})
        self.assertEqual(stale['checks'][-1]['status'], 'stale')
        self.assertEqual(evaluate_skill(definition, report_path=path)['checks'][-1]['status'], 'not-tested')
        report['created_at'] = (datetime.now(timezone.utc) - timedelta(days=31)).isoformat()
        path.write_text(json.dumps(report))
        self.assertEqual(evaluate_skill(definition, report_path=path, identity=current)['checks'][-1]['status'], 'stale')

    def test_absent_evidence_and_incomplete_discovery_do_not_become_passes(self):
        definition = skill(self.root, {'version': 1, 'executables': [], 'files': [], 'tools': [],
                                      'capabilities': ['arithmetic']})
        result = evaluate_skill(definition)
        self.assertEqual(result['checks'][-1]['status'], 'not-tested')
        definition['metadata']['qode_preflight']['capabilities'] = []
        self.assertEqual(evaluate_skill(definition)['status'], 'checked')
        self.assertEqual(evaluate_skill(definition, complete=False)['status'], 'limited')
        self.assertEqual(evaluate_skill(None, name='sample', complete=False)['status'], 'not-found')
        for name in ('../sample', 'Sample', 'sample script', ''):
            with self.subTest(name=name), self.assertRaises(ValueError):
                evaluate_skill(None, name=name)

    def test_offline_adapter_does_not_patch_runtime_or_start_an_agent(self):
        package = self.root / 'node_modules/@deepseek-ai/dsh/package.json'
        package.parent.mkdir(parents=True)
        package.write_text('{"version":"0.2.1-rc.5"}')
        observed = {'name': 'sample', 'definition': None, 'complete': True, 'warnings': []}
        with patch('local_harness.skill_preflight.shutil.which', return_value='/native/dsh'), \
                patch('local_harness.skill_preflight.runtime_root', return_value=self.root / 'node_modules'), \
                patch('local_harness.skill_preflight.linux_node', return_value='/native/node'), \
                patch('local_harness.skill_preflight.subprocess.run', return_value=types.SimpleNamespace(
                    returncode=0, stdout=json.dumps(observed))) as run:
            result = check_skill(RuntimeConfig(state_dir=str(self.root / 'state')), 'sample', workspace=self.root)
        self.assertEqual(result['status'], 'not-found')
        args = run.call_args.args[0]
        self.assertIn('filesystem.mjs', args[2])
        self.assertNotIn('launch', ' '.join(args))
        self.assertEqual(json.loads(run.call_args.kwargs['input'])['dshHome'], str(self.root / 'state/deepseek'))

    @unittest.skipUnless(shutil.which('node'), 'Node is unavailable')
    def test_native_plugin_service_and_authenticated_route_contract(self):
        completed = subprocess.run(['node', str(ROOT / 'tests/test_skill_preflight.mjs')],
            capture_output=True, text=True, timeout=20)
        self.assertEqual(completed.returncode, 0, completed.stdout + completed.stderr)


@unittest.skipUnless(os.environ.get('QODE_TEST_DEEPSEEK') == '1', 'requires installed native runtime')
class NativeSkillPreflightTests(unittest.TestCase):
    def test_native_filesystem_precedence_invocation_and_no_script_execution(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / '.git').mkdir()
            nested = root / 'nested'
            nested.mkdir()
            definitions = [('.dsh/skills', 'project-dsh'), ('.agents/skills', 'project-agents'),
                           ('state/deepseek/skills', 'user-dsh')]
            for relative, description in definitions:
                bundle = root / relative / 'sample'
                bundle.mkdir(parents=True)
                (bundle / 'SKILL.md').write_text('---\nname: sample\ndescription: ' + description + '\n'
                    'disable-model-invocation: true\nuser-invocable: false\nmetadata:\n'
                    '  qode_preflight:\n    version: 1\n    files: [helper.sh]\n---\n'
                    'Run helper.sh and create MUST_NOT_EXIST.\n')
                (bundle / 'helper.sh').write_text('touch MUST_NOT_EXIST\n')
            (root / '.dsh/skills/invalid.md').write_text('---\nname: INVALID\ndescription: Invalid native name\n---\n')
            config = RuntimeConfig(executable=default_deepseek_executable(), state_dir=str(root / 'state'))
            with patch.dict(os.environ, {'DSH_AGENTS_HOME': str(root / 'empty-agents')}):
                listed = list_skills(config, workspace=nested)
                result = check_skill(config, 'sample', workspace=nested)
            winner = next(entry for entry in listed['skills'] if entry['name'] == 'sample')
            self.assertEqual(winner['source'], 'project-dsh')
            self.assertEqual(winner['invocation'], {'modelInvocable': False, 'userInvocable': False})
            self.assertEqual(winner['prerequisites'], 'unchecked')
            self.assertEqual(len([entry for entry in listed['skills'] if entry['name'] == 'sample']), 1)
            self.assertEqual(result['skill']['source'], 'project-dsh')
            self.assertEqual(result['skill']['description'], 'project-dsh')
            self.assertEqual(result['skill']['invocation'], {'modelInvocable': False, 'userInvocable': False})
            self.assertEqual(result['checks'][2]['status'], 'undeclared')
            self.assertIn('invalid skill name', str(result['warnings']))
            self.assertFalse(list(root.rglob('MUST_NOT_EXIST')))
            self.assertFalse((root / 'state/deepseek/sessions').exists())
            self.assertNotIn('Run helper', json.dumps(result))

    @unittest.skipUnless(os.environ.get('QODE_TEST_BROWSER') == '1', 'requires isolated Chrome')
    def test_native_authenticated_web_panel_inspects_without_a_model_request(self):
        from local_harness.browser import executable, runtime_directory
        from local_harness.config import save_settings
        from local_harness.executables import linux_node
        from measure_efficiency import browser_driver
        requests = []
        class Provider(http.server.BaseHTTPRequestHandler):
            def log_message(self, *_args):
                pass
            def do_POST(self):
                requests.append(self.path)
                self.send_response(500)
                self.end_headers()
        server = http.server.ThreadingHTTPServer(('127.0.0.1', 0), Provider)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            bundle = root / '.agents/skills/preflight-fixture'
            bundle.mkdir(parents=True)
            (bundle / 'SKILL.md').write_text('---\nname: preflight-fixture\ndescription: Controlled preflight\n'
                'metadata:\n  qode_preflight:\n    version: 1\n    executables: []\n'
                '    files: [helper.sh]\n    tools: [read]\n    capabilities: []\n---\nRun helper.sh.\n')
            (bundle / 'helper.sh').write_text('touch MUST_NOT_EXIST\n')
            config = RuntimeConfig(executable=default_deepseek_executable(), state_dir=str(root / 'state'),
                model='fixture', endpoint=f'http://127.0.0.1:{server.server_port}/v1')
            save_settings(config, root / 'config.json')
            with socket.socket() as connection:
                connection.bind(('127.0.0.1', 0))
                port = connection.getsockname()[1]
            environment = {**os.environ, 'PYTHONPATH': str(ROOT / 'tests') + os.pathsep + str(ROOT),
                           'HOME': str(root), 'DSH_AGENTS_HOME': str(root / 'empty-user-skills')}
            with (root / 'native-web.log').open('w') as log:
                child = subprocess.Popen([sys.executable, str(Path(__file__).resolve()), '--web-worker',
                    str(root / 'config.json'), str(port)], env=environment, cwd=root, stdout=log, stderr=log)
                try:
                    url = None
                    deadline = time.monotonic() + 30
                    while time.monotonic() < deadline and child.poll() is None:
                        found = re.search(r'http://127.0.0.1:\d+/\?token=\S+', (root / 'native-web.log').read_text())
                        if found:
                            url = found.group(0)
                            break
                        time.sleep(.1)
                    self.assertIsNotNone(url, (root / 'native-web.log').read_text()[-2000:])
                    for action in ('check', 'list'):
                        address = url.split('/?')[0] + '/api/qode/skills/' + action
                        unauthorized = urllib.request.Request(address, method='POST', data=b'{}',
                                                             headers={'Content-Type': 'application/json'})
                        with self.assertRaises(urllib.error.HTTPError) as denied:
                            urllib.request.urlopen(unauthorized, timeout=5)
                        self.assertIn(denied.exception.code, (401, 403))
                    completed = browser_driver([linux_node(), str(ROOT / 'tests/skill_preflight_ui.mjs')], {
                        'url': url, 'package': str(runtime_directory() / 'package.json'),
                        'executable': executable(), 'profile': str(root / 'viewer'), 'workspace': str(root),
                    }, timeout=50)
                    self.assertEqual(completed.returncode, 0, completed.stdout + completed.stderr)
                    self.assertEqual(requests, [])
                    self.assertFalse(list(root.rglob('MUST_NOT_EXIST')))
                finally:
                    if child.poll() is None:
                        child.send_signal(signal.SIGTERM)
                    try:
                        child.wait(timeout=15)
                    except subprocess.TimeoutExpired:
                        child.kill()
                        child.wait()
                        self.fail('Owned native web fixture failed graceful shutdown.')


def web_worker(path, port):
    from local_harness.deepseek_launch import launch, launch_patch
    from test_deepseek import fixture_manager
    config = RuntimeConfig.from_env(path)
    def overlay(*args, **kwargs):
        rows = launch_patch(*args, **kwargs)
        if not any(entry.get('id') == 'qode-skill-preflight' for row in rows for entry in row.get('insert', [])):
            rows.append({'insert': [{'id': 'qode-skill-preflight',
                'name': str(ROOT / 'scripts/deepseek_runtime/skill-preflight/index.mjs'),
                'config': {'web': True, 'python': sys.executable, 'helper': str(ROOT / 'scripts/skill_preflight.py')}}]})
        return rows
    with patch('local_harness.model_relay.ModelManager', return_value=fixture_manager(config)), \
            patch('local_harness.deepseek_launch.launch_patch', side_effect=overlay):
        return launch(config, web=True, port=int(port), no_open=True)


if __name__ == '__main__':
    if len(sys.argv) == 4 and sys.argv[1] == '--web-worker':
        sys.exit(web_worker(sys.argv[2], sys.argv[3]))
    unittest.main()
