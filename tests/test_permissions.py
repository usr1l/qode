import unittest

from local_harness.permissions import ApprovalQueue
from local_harness.edit_policy import MAX_EDIT_DIFF_CHARS


class ApprovalQueueTests(unittest.TestCase):
    def setUp(self):
        self.queue = ApprovalQueue()
        self.params = {'threadId': 'thread', 'turnId': 'turn', 'itemId': 'item',
                       'command': 'echo "<untrusted>"', 'cwd': '/fixture'}

    def add(self, params=None):
        self.queue.add(12, 'item/commandExecution/requestApproval', params or self.params,
                       'thread', 'turn', '/workspace')

    def test_unsupported_or_incomplete_requests_never_become_actionable(self):
        for override in ({'turnId': 'other'}, {'threadId': 'other'}, {'itemId': None},
                         {'networkApprovalContext': {'host': 'example.com'}},
                         {'command': 'x' * 12001}, {'availableDecisions': 'accept'}):
            with self.subTest(override=override), self.assertRaises(ValueError):
                self.add({**self.params, **override})
            self.assertEqual(self.queue.snapshot(), [])

    def test_decisions_are_scoped_single_use_and_do_not_grant_persistent_rules(self):
        self.add({**self.params, 'availableDecisions': ['decline', 'cancel'],
                  'additionalPermissions': {'fileSystem': {'write': ['/fixture']}}})
        request = self.queue.snapshot()[0]
        self.assertIn('/fixture', request['additional_permissions'])
        for decision in ('accept', 'acceptForSession', {'acceptWithExecpolicyAmendment': []}):
            with self.assertRaises(ValueError):
                self.queue.decide(request['id'], decision)
        self.assertEqual(self.queue.responses(), [])
        self.queue.decide(request['id'], 'decline')
        self.assertEqual(self.queue.responses(), [{'id': 12, 'result': {'decision': 'decline'}}])
        self.assertEqual(self.queue.responses(), [])
        with self.assertRaises(LookupError):
            self.queue.decide(request['id'], 'accept')
        self.queue.resolved(12)
        self.assertEqual(self.queue.snapshot(), [])

    def test_stop_overrides_an_unsent_allow_and_clears_stale_requests(self):
        self.add()
        request = self.queue.snapshot()[0]
        self.queue.decide(request['id'], 'accept')
        self.assertEqual(self.queue.responses(cancelled=True), [{'id': 12, 'result': {'decision': 'cancel'}}])
        self.queue.clear()
        with self.assertRaises(LookupError):
            self.queue.decide(request['id'], 'accept')

    def test_file_approvals_require_complete_bounded_native_changes(self):
        changes = [{'path': '/workspace/example.txt', 'kind': {'type': 'update'},
                    'diff': '@@\n-before\n+<untrusted>\n'}]
        for invalid in (None, [], [{'path': '/a', 'kind': {'type': 'add'}, 'diff': 'x' * (MAX_EDIT_DIFF_CHARS + 1)}]):
            with self.assertRaises(ValueError):
                self.queue.add(12, 'item/fileChange/requestApproval', self.params,
                               'thread', 'turn', '/workspace', changes=invalid)
            self.assertEqual(self.queue.snapshot(), [])
        self.queue.add(12, 'item/fileChange/requestApproval', self.params,
                       'thread', 'turn', '/workspace', changes=changes)
        request = self.queue.snapshot()[0]
        self.assertEqual(request['changes'], changes)
        self.assertEqual(request['kind'], 'file')
        self.assertEqual(self.queue.responses(), [])
