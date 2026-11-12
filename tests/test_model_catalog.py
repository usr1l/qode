"""Installed-model discovery and identical web/headless provider metadata."""

from dataclasses import replace
import tempfile
import unittest
from unittest.mock import patch

from local_harness.config import RuntimeConfig
from local_harness.deepseek_launch import launch_patch
from local_harness.model_catalog import HarnessModelCatalog
from local_harness.model_relay import ModelRelay
from local_harness.models import ModelError, ModelManager
from test_models import Backend, FakeAdapter, instance, model


class ModelCatalogTests(unittest.TestCase):
    def setUp(self):
        self.config = RuntimeConfig(model='loaded-q6', context_tokens=65536)
        self.backend = Backend([
            model('q6', 'Q6_K', display_name='Qwen 9B', loaded_instances=[instance('loaded-q6', 65536)],
                  capabilities={'vision': True}),
            model('q8', 'Q8_0', display_name='Qwen 9B'),
            model('short', max_context_length=8192),
            model('embedding', type='embedding'),
        ])
        self.adapter = FakeAdapter(self.backend)

    def catalog(self, config=None):
        config = config or self.config
        manager = ModelManager(config, self.backend, self.adapter)
        return HarnessModelCatalog(config, manager.inventory(config.model))

    def test_downloads_quantizations_modalities_and_context_are_shared_by_both_profiles(self):
        catalog = self.catalog()
        rows = {m['id']: m for m in catalog.entries}
        self.assertEqual(set(rows), {'loaded-q6', 'q8', 'short'})
        self.assertEqual(rows['loaded-q6']['name'], 'Qwen 9B (Q6_K) [loaded]')
        self.assertEqual(rows['q8']['name'], 'Qwen 9B (Q8_0) [not loaded]')
        self.assertEqual(rows['loaded-q6']['input'], ['text', 'image'])
        self.assertEqual(rows['q8']['input'], ['text'])
        self.assertEqual(rows['short']['contextWindow'], 8192)
        self.assertEqual(rows['loaded-q6']['contextWindow'], 65536)
        for web in (False, True):
            with self.subTest(web=web):
                patch_rows = {r['id']: r['config'] for r in launch_patch(
                    self.config, 'http://127.0.0.1:123/v1', web=web, catalog=catalog) if 'config' in r}
                self.assertEqual(patch_rows['llm-pi-ai']['providers']['qode-local']['models'], catalog.entries)
                self.assertEqual(patch_rows['agent-default-model']['model'], 'loaded-q6')
        self.assertEqual(self.adapter.calls, [])  # Discovery never loads or generates.
        self.assertTrue(all(path == '' for path, _ in self.backend.calls))

    def test_native_preset_grouping_and_multiple_loaded_instances_keep_exact_identity(self):
        self.backend.models.append(model('preset', loaded_instances=[instance('second-q6', 32768)]))
        config = replace(self.config, model='second-q6', model_aliases={'preset': 'q6'})
        catalog = self.catalog(config)
        self.assertEqual(catalog.selected, 'second-q6')
        self.assertEqual(catalog.require_loaded('second-q6'), 'preset')
        self.assertEqual(len(catalog.entries), 4)
        self.assertIn('second-q6', next(m['name'] for m in catalog.entries if m['id'] == 'second-q6'))
        self.assertEqual(next(m['contextWindow'] for m in catalog.entries if m['id'] == 'second-q6'), 32768)

    def test_explicit_download_selection_resolves_only_that_download(self):
        self.assertEqual(self.catalog(replace(self.config, model='q6')).selected, 'loaded-q6')
        missing = self.catalog(replace(self.config, model='old-instance'))
        self.assertEqual(missing.selected, 'old-instance')
        with self.assertRaisesRegex(ValueError, 'qode load'):
            missing.require_loaded('old-instance')
        with self.assertRaisesRegex(ValueError, 'qode load q8'):
            missing.require_loaded('q8')
        for invalid in ('unknown', [], None):
            with self.assertRaises(ValueError):
                missing.require_loaded(invalid)

    def test_readable_names_preserve_variants_and_exact_routing_in_both_interfaces(self):
        self.backend.models = [
            model('qwen3.5-9b@q8_k_xl', 'Q8_K_XL', display_name='Qwen3.5 9B UD', size_bytes=13 * 1024**3),
            model('qwen3.5-9b@q6_k', 'Q6_K', display_name='Qwen3.5 9B', size_bytes=8 * 1024**3,
                  loaded_instances=[instance('loaded-q6', 65536)]),
        ]
        catalog = self.catalog()
        self.assertEqual([row['id'] for row in catalog.entries], ['loaded-q6', 'qwen3.5-9b@q8_k_xl'])
        self.assertEqual(catalog.entries[0]['name'], 'Qwen 3.5 9B (Q6_K) [loaded]')
        self.assertEqual(catalog.entries[1]['name'], 'Qwen 3.5 9B (Q8_K_XL, UD) [not loaded]')
        self.assertEqual(catalog.require_loaded('loaded-q6'), 'qwen3.5-9b@q6_k')
        for web in (False, True):
            providers = next(row['config']['providers'] for row in launch_patch(
                self.config, 'http://127.0.0.1:123/v1', web=web, catalog=catalog) if row['id'] == 'llm-pi-ai')
            self.assertEqual(providers['qode-local']['models'], catalog.entries)
        self.assertEqual(self.adapter.calls, [])

    def test_filename_fallback_keeps_precision_without_duplicate_suffix_or_terminal_controls(self):
        self.backend.models = [
            model('publisher/Qwen3.5-9B-UD-Q8_K_XL.gguf', '', display_name=''),
            model('custom-key', 'Q6_K', display_name='Custom Model (Q6_K)\x07'),
        ]
        config = replace(self.config, model='custom-key')
        rows = {row['id']: row['name'] for row in self.catalog(config).entries}
        self.assertEqual(rows['publisher/Qwen3.5-9B-UD-Q8_K_XL.gguf'], 'Qwen 3.5 9B (Q8_K_XL, UD) [not loaded]')
        self.assertEqual(rows['custom-key'], 'Custom Model (Q6_K) [not loaded]')

    def test_ambiguous_ids_and_inventory_failure_are_not_silently_hidden(self):
        self.backend.models[1]['loaded_instances'] = [instance('loaded-q6')]
        with self.assertRaisesRegex(ModelError, 'Ambiguous'):
            self.catalog()
        with tempfile.TemporaryDirectory() as state:
            config = replace(self.config, state_dir=state)
            with patch('local_harness.model_relay.ModelManager') as manager:
                manager.return_value.inventory.side_effect = ModelError('inventory unavailable')
                with self.assertRaisesRegex(ModelError, 'inventory unavailable'):
                    ModelRelay(config)
                manager.return_value.adapter.close.assert_called_once()


if __name__ == '__main__':
    unittest.main()
