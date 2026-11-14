"""SDK GPU alias verification with controlled snapshots and no model access."""

from copy import deepcopy
from types import SimpleNamespace
import unittest

from local_harness.config import RuntimeConfig
from local_harness.models import ModelManager
from test_models import SDK_CONFIG


class GPUSettingsVerificationTests(unittest.TestCase):
    def verify(self, actual_gpu, expected_gpu):
        snapshot = {'info': {'identifier': 'fixture', 'modelKey': 'download'},
                    'config': {**deepcopy(SDK_CONFIG), 'gpu': deepcopy(actual_gpu)}}
        original = deepcopy(snapshot)
        class Adapter:
            def call(self, action):
                if action != 'snapshot':
                    raise AssertionError('Only the in-memory snapshot is permitted')
                return [snapshot]
        config = RuntimeConfig(model_load_options={'gpu': deepcopy(expected_gpu)})
        manager = SimpleNamespace(config=config, adapter=Adapter())
        settings = {'context_tokens': 32768, 'max_output_tokens': 2048, 'temperature': .1,
                    'model_load_options': {'gpu': deepcopy(expected_gpu)}}
        result = ModelManager.verify_instance(manager, 'fixture', 'download', settings=settings)
        self.assertEqual(snapshot, original)
        self.assertEqual(result['config'], original['config'])
        self.assertEqual(settings['model_load_options']['gpu'], expected_gpu)
        return result

    def test_exact_initial_gpu_snapshot_keeps_off_expert_ratio(self):
        gpu = {'splitStrategy': 'evenly', 'disabledGpus': [], 'ratio': .16,
               'numCpuExpertLayersRatio': 'off'}
        self.assertEqual(self.verify(gpu, gpu)['mismatches'], [])

    def test_numeric_and_alias_ratios_compare_symmetrically(self):
        for name in ('ratio', 'numCpuExpertLayersRatio'):
            for expected, actual in (('off', 0), (0, 'off'), ('off', 'off'),
                                     ('max', 1), (1, 'max'), ('max', 'max'), (.16, .16)):
                with self.subTest(name=name, expected=expected, actual=actual):
                    self.assertEqual(self.verify({name: actual}, {name: expected})['mismatches'], [])

    def test_different_ratio_and_other_gpu_settings_still_fail(self):
        for name in ('ratio', 'numCpuExpertLayersRatio'):
            for expected, actual in (('off', 1), ('max', 0), (.16, .22), ('off', .01)):
                with self.subTest(name=name, expected=expected, actual=actual):
                    self.assertEqual(self.verify({name: actual}, {name: expected})['mismatches'], ['gpu'])
        for expected, actual in (({'splitStrategy': 'evenly'}, {'splitStrategy': 'favor-main-gpu'}),
                                 ({'disabledGpus': []}, {'disabledGpus': [0]}),
                                 ({'numCpuExpertLayersRatio': 'off'}, {})):
            self.assertEqual(self.verify(actual, expected)['mismatches'], ['gpu'])


if __name__ == '__main__':
    unittest.main()
