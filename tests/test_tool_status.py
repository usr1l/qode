"""Read-only tool presentation and explicit advanced controls, without inference."""
import unittest
from local_harness.profile_editor import edit_fields
from local_harness.tool_status import format_tools


class ToolStatusTests(unittest.TestCase):
    def test_snapshot_keeps_visibility_separate_from_execution_and_unknown_admission(self):
        snapshot = {'schema': 'qode.tool-policy', 'version': 1,
                    'configured_policy': 'auto', 'discovered_groups': [],
                    'last_admitted_tools': [], 'admitted_basis': 'no-request-yet', 'reset_allowed': True}
        text = format_tools(snapshot)
        self.assertIn('No model request has admitted tools yet', text)
        self.assertIn('Native approvals still apply', text)
        snapshot.update(last_admitted_tools=['bash', 'read'], discovered_groups=['browser'],
                        admitted_basis='last-native-request-header', reset_allowed=False)
        text = format_tools(snapshot)
        self.assertIn('Last model request admitted 2 tools', text)
        self.assertIn('blocked until the native idle boundary', text)
        for change in ({'version': True}, {'configured_policy': 'approve'}, {'last_admitted_tools': 'bash'},
                       {'reset_allowed': 1}, {'last_admitted_tools': ['x'] * 257}):
            with self.subTest(change=change), self.assertRaises(ValueError):
                format_tools({**snapshot, **change})

    def test_advanced_editor_preserves_draft_and_requires_explicit_expansion(self):
        fields = [{'path': ['temperature'], 'label': 'Temperature', 'type': 'enum', 'choices': [.1, .2]},
                  {'path': ['tool_catalog'], 'label': 'Tool policy', 'type': 'enum',
                   'choices': ['auto', 'general'], 'advanced': True}]
        class View:
            def __init__(self): self.steps = iter([0, .2, 'advanced', 1, 'general', 'advanced', 'save'])
            def say(self, *_args): pass
            def choose(self, title, choices, selected):
                result = next(self.steps)
                if title == 'Settings':
                    labels = dict(choices)
                    if result == 0: self.assertions.assertNotIn(1, labels)
                    if result == 1: self.assertions.assertIn(1, labels)
                    self.assertions.assertIn(result, labels)
                return result
        view = View(); view.assertions = self
        original = {'temperature': .1, 'tool_catalog': 'auto'}
        result = edit_fields(view, 'Settings', original, fields, 'Save')
        self.assertEqual(result, {'temperature': .2, 'tool_catalog': 'general'})
        self.assertEqual(original, {'temperature': .1, 'tool_catalog': 'auto'})
