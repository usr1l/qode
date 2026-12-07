"""Capture one returned character ordering while the frozen property check rejects it."""
import json
import unittest


class OrderReplay(unittest.TestCase):
    def test_invalid_order(self):
        global compare
        original=compare
        seen=[]
        def observe(test, case, args, actual, expected):
            self.assertIs(type(actual), str)
            self.assertLessEqual(len(actual), 96)
            seen.append(actual)
            return original(test, case, args, actual, expected)

        compare=observe
        try:
            with self.assertRaises(AssertionError):
                _FROZEN_CHECK(unittest.TestCase())
        finally:
            compare=original
        self.assertEqual(len(seen), 1)
        print(_WITNESS_MARKER + json.dumps({'actual':seen[0]}, ensure_ascii=True))
