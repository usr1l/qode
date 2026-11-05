import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from local_harness.config import RuntimeConfig
from local_harness.model_transport import AdapterError, AdapterSetupError, ModelAdapter, host_memory


FAKE_SERVICE = '''import json, os, sys
for line in sys.stdin:
    value=json.loads(line)
    if value['action']=='eof': break
    if value['action']=='silent': continue
    print(json.dumps({'id':value['id'],'event':'progress','progress':.5}),flush=True)
    print(json.dumps({'id':value['id'],'result':{'action':value['action'],'token_inherited':'LM_API_TOKEN' in os.environ,'isolated_signals':os.getpgrp()!=os.getpgid(os.getppid())}}),flush=True)
'''


class TransportTests(unittest.TestCase):
    def test_real_stdio_progress_timeout_eof_and_sanitized_environment(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory)
            (root/'node_modules/@lmstudio/sdk').mkdir(parents=True)
            (root/'node_modules/@lmstudio/sdk/package.json').write_text('{"version":"2.0.0"}')
            (root/'service.mjs').write_text(FAKE_SERVICE)
            config=RuntimeConfig(state_dir=str(root/'state'),model_service_node=sys.executable)
            with patch('local_harness.model_transport.SERVICE_DIR', root), \
                 patch('local_harness.model_transport.subprocess.run', return_value=subprocess.CompletedProcess([],0,'{"platform":"linux","major":22,"minor":20}','')), \
                 patch.dict('os.environ', {'LM_API_TOKEN':'must-not-inherit'}):
                adapter=ModelAdapter(config)
                try:
                    progress=[]
                    identifier,result=adapter.begin('estimate', progress=progress.append)
                    value=adapter.finish(identifier,result,2)
                    self.assertEqual(progress,[.5]);self.assertFalse(value['token_inherited'])
                    self.assertTrue(value['isolated_signals'])
                    with self.assertRaisesRegex(AdapterError,'unknown'):
                        adapter.call('silent',timeout=.05)
                    with self.assertRaisesRegex(AdapterError,'unknown'):
                        adapter.call('eof',timeout=2)
                    adapter._process.wait(timeout=2)
                    self.assertEqual(adapter.call('estimate')['action'],'estimate')
                finally:adapter.close()

    def test_missing_or_wrong_dependency_cannot_start_a_load(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory)
            with patch('local_harness.model_transport.SERVICE_DIR',root):
                adapter=ModelAdapter(RuntimeConfig())
                with self.assertRaises(AdapterSetupError):adapter.begin('load',key='fixture')
                (root/'node_modules/@lmstudio/sdk').mkdir(parents=True)
                (root/'node_modules/@lmstudio/sdk/package.json').write_text('{"version":"1.5.0"}')
                with self.assertRaises(AdapterSetupError):adapter.begin('load',key='fixture')

    def test_probe_must_be_bound_to_endpoint_and_measure_windows(self):
        config=RuntimeConfig(model_host_probe={'endpoint':'http://127.0.0.1:9999/v1','node':'node.exe'})
        with patch('local_harness.model_transport.subprocess.run') as run:
            self.assertIn('error',host_memory(config));run.assert_not_called()
        config=RuntimeConfig(deployment='wsl-windows', model_host_probe={'endpoint':'http://127.0.0.1:1234/v1','node':'node.exe'})
        for platform in ('linux','win32'):
            value={'platform':platform,'available_ram':12345,'gpus':[]}
            with patch('local_harness.model_transport.subprocess.run',return_value=subprocess.CompletedProcess([],0,json.dumps(value),'')) as run:
                result=host_memory(config)
                self.assertEqual('error' in result,platform!='win32')
                self.assertNotIn('shell',run.call_args.kwargs)
