"""New-chat Auto policy and non-mutating legacy preference preservation."""
from pathlib import Path
import tempfile
import unittest

from local_harness.config import RuntimeConfig
from local_harness.thread_settings import ensure_thread, thread_defaults, view_thread
from scripts.thread_settings import request


class AutoToolPolicySettingsTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.config = RuntimeConfig(state_dir=str(self.root / 'state'))

    def test_new_chat_auto_and_existing_legacy_records_remain_distinct(self):
        defaults = thread_defaults(self.config)
        self.assertEqual(defaults['tool_catalog'], 'auto')
        legacy = {key: value for key, value in defaults.items() if key != 'tool_catalog'}
        old = ensure_thread(self.config, 'old-chat', legacy)
        path = Path(self.config.state_dir) / 'thread-settings/old-chat.json'
        before = path.read_bytes()
        self.assertEqual(view_thread(self.config, 'old-chat'), old)
        self.assertEqual(ensure_thread(self.config, 'old-chat'), old)
        self.assertEqual(path.read_bytes(), before)
        self.assertEqual(ensure_thread(self.config, 'new-chat')['settings']['tool_catalog'], 'auto')

    def test_established_native_initialization_preserves_policy_and_explicit_overrides(self):
        defaults = thread_defaults(self.config)
        def initialize(session, established=False):
            return request('', {'action': 'initialize', 'session_id': session, 'defaults': defaults,
                'preserve_reasoning_default': established}, self.config.state_dir)
        self.assertNotIn('tool_catalog', initialize('old-no-sidecar', True)['settings'])
        explicit = initialize('new-auto')
        self.assertEqual(explicit['settings']['tool_catalog'], 'auto')
        self.assertEqual(initialize('new-auto', True), explicit)
        coding = ensure_thread(self.config, 'old-coding', {**defaults, 'tool_catalog': 'coding', 'tool_loading': 'eager'})
        self.assertEqual(initialize('old-coding', True), coding)

    def test_pending_and_legacy_views_are_read_only_and_explain_advanced_overrides(self):
        pending = view_thread(self.config)
        self.assertEqual(pending['settings']['tool_catalog'], 'auto')
        self.assertNotIn('tool_catalog', view_thread(self.config, 'old-missing')['settings'])
        self.assertFalse(Path(self.config.state_dir).exists())
        fields = {field['path'][0]: field for field in pending['fields']}
        self.assertTrue(fields['tool_loading']['advanced'])
        self.assertEqual(fields['tool_catalog']['default'], 'general')
        self.assertEqual(fields['tool_catalog']['advanced_choices'], ['general', 'coding'])
        self.assertIn('grants no permissions', fields['tool_catalog']['description'])
