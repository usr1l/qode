"""Model metadata for local turns using controlled REST and SDK inventories."""

from dataclasses import replace
import json
import tempfile
import unittest
from unittest.mock import patch

from local_harness.config import RuntimeConfig
from local_harness.coordination import ModelAccessBusy
from local_harness.model_relay import ModelRelay
from local_harness.models import ModelManager
from test_models import Backend, FakeAdapter, instance, model


class ModelBindingTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.config = RuntimeConfig(state_dir=temporary.name, model='current', model_aliases={'preset': 'base'})
        self.loaded = dict(instance('current'), reference='private-sdk-reference')
        self.base = model('base', loaded_instances=[self.loaded])
        self.alias = model('preset')
        self.backend = Backend([self.base, self.alias, model('other')])
        self.adapter = FakeAdapter(self.backend)
        self.relay = ModelRelay(self.config, models=ModelManager(self.config, self.backend, self.adapter))
        self.addCleanup(self.relay.close)

    def test_binding_is_private_stable_and_independent_of_saved_settings(self):
        result = self.relay.live_models()
        binding = result['_qode_model_binding']
        self.assertRegex(binding, r'^[0-9a-f]{64}$')
        self.assertNotIn(self.loaded['reference'], json.dumps(result))
        self.assertNotIn(binding, json.dumps([result['qode'], result['data']]))
        self.relay.config = replace(self.config, temperature=.8, context_tokens=65536)
        self.assertEqual(self.relay.live_models()['_qode_model_binding'], binding)
        self.assertEqual([action for action, _ in self.adapter.calls], ['snapshot', 'snapshot'])

    def test_binding_tracks_exact_native_key_reference_context_and_canonical_key(self):
        def binding():
            return self.relay.live_models()['_qode_model_binding']

        original = binding()
        self.loaded['reference'] = 'reloaded'
        self.assertNotEqual(binding(), original)
        self.loaded['reference'] = 'private-sdk-reference'
        self.loaded['config']['context_length'] = 8192
        self.assertNotEqual(binding(), original)
        self.loaded['config']['context_length'] = 32768
        self.loaded['id'] = 'renamed'
        self.assertNotEqual(binding(), original)
        self.loaded['id'] = 'current'
        self.base['loaded_instances'] = []
        self.alias['loaded_instances'] = [self.loaded]
        same_group = binding()
        self.assertNotEqual(same_group, original)
        self.relay.config = replace(self.config, model_aliases={})
        self.assertNotEqual(binding(), same_group)

    def test_no_binding_for_empty_or_conflicting_inventory(self):
        self.alias['loaded_instances'] = [instance('extra')]
        self.assertNotIn('_qode_model_binding', self.relay.live_models())
        self.base['loaded_instances'] = self.alias['loaded_instances'] = []
        self.assertNotIn('_qode_model_binding', self.relay.live_models())
        self.assertEqual(self.adapter.calls, [])

    def test_disagreement_or_incomplete_sdk_snapshot_cannot_issue_a_binding(self):
        row = self.adapter.call('snapshot')[0]
        for change in ({'instanceReference': ''}, {'modelKey': 'preset'}, {'identifier': 'different'},
                       {'deviceIdentifier': 'remote'}):
            row_with_change = {**row, 'info': {**row['info'], **change}}
            with self.subTest(change=change), patch.object(self.adapter, 'call', return_value=[row_with_change]):
                with self.assertRaises(ModelAccessBusy):
                    self.relay.live_models()
        for snapshots in (None, [], [None], [row, row], [{**row, 'config': {'contextLength': 8192}}]):
            with self.subTest(snapshots=snapshots), patch.object(self.adapter, 'call', return_value=snapshots):
                with self.assertRaises(ModelAccessBusy):
                    self.relay.live_models()
