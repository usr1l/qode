"""Observe the reachable output values while replaying one frozen linked-list check."""
import json
import sys
import unittest


class LinkedResultReplay(unittest.TestCase):
    def test_reachable_values(self):
        global nodes
        original = nodes
        observed = []

        def record(head):
            chain = original(head)
            frame = sys._getframe(1)
            if frame.f_code is exercise.__code__ and 'actual' in frame.f_locals and frame.f_locals['actual'] is head:
                self.assertLessEqual(len(chain), 16)
                values = [node.val for node in chain]
                self.assertTrue(all(type(value) is int and value.bit_length() <= 128 for value in values))
                observed.append(values)
            return chain

        nodes = record
        try:
            with self.assertRaises(AssertionError):
                _FROZEN_CHECK(unittest.TestCase())
        finally:
            nodes = original
        self.assertEqual(len(observed), 1)
        print(_WITNESS_MARKER + json.dumps({'values': observed[0]}))
