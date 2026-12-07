"""Secondary sandbox replay. The host supplies a frozen check and random marker."""
import json
import math
import unittest


def bounded_value(value, depth=0):
    """Copy only small JSON-compatible scalars and arrays; never stringify custom objects."""
    if depth > 5:
        raise ValueError('Nested result exceeds the diagnostic limit')
    if value is None or type(value) is bool:
        return value
    if type(value) is int and value.bit_length() <= 128:
        return value
    if type(value) is float and math.isfinite(value):
        return value
    if type(value) is str and len(value) <= 160:
        return value
    if type(value) in (list, tuple) and len(value) <= 16:
        return [bounded_value(item, depth + 1) for item in value]
    raise ValueError('Unsupported or oversized diagnostic value')


class CounterexampleReplay(unittest.TestCase):
    def test_first_mismatch(self):
        observer = unittest.TestCase()
        equality = observer.assertEqual
        index = 0
        evidence = None

        def check(actual, expected, message=None):
            nonlocal index, evidence
            ordinal = index
            index += 1
            try:
                equality(actual, expected, message)
            except AssertionError as error:
                detail = str(error)
                if len(detail) > 900:
                    raise ValueError('Assertion detail exceeds the diagnostic limit')
                evidence = {'index': ordinal, 'method': message, 'actual': bounded_value(actual),
                            'expected': bounded_value(expected), 'assertion': detail}
                raise

        observer.assertEqual = check
        with self.assertRaises(AssertionError):
            _FROZEN_CHECK(observer)
        self.assertIsNotNone(evidence)
        payload = json.dumps(evidence, ensure_ascii=True, allow_nan=False)
        self.assertLessEqual(len(payload), 2048)
        print(_WITNESS_MARKER + payload)
