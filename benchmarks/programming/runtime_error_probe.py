"""Replay one failing contract call in the sandbox and inspect its innermost frame."""
import dis
import json
import unittest


class CandidateRuntimeReplay(unittest.TestCase):
    def test_candidate_exception(self):
        errors = (AttributeError, IndexError, KeyError, NameError, TypeError, ValueError, ZeroDivisionError)
        try:
            _FROZEN_CHECK(unittest.TestCase())
        except errors as exc:
            traceback = exc.__traceback__
            while traceback.tb_next is not None:
                traceback = traceback.tb_next
            self.assertEqual(traceback.tb_frame.f_code.co_filename, '/workspace/solution.py')
            self.assertIn(type(exc), errors)
            detail = {'type': type(exc).__name__, 'line': traceback.tb_lineno}
            if type(exc) is NameError:
                op = next(i for i in dis.get_instructions(traceback.tb_frame.f_code)
                          if i.offset == traceback.tb_lasti)
                self.assertIn(op.opname, ('LOAD_GLOBAL','LOAD_NAME'))
                self.assertEqual(op.argval, exc.name)
                detail['identifier'] = exc.name
            if type(exc) is AttributeError and exc.obj is None:
                name = exc.name
                if type(name) is str and name.isascii() and name.isidentifier() and len(name) <= 64:
                    detail['none_attribute'] = name
        else:
            self.fail('The candidate did not raise an exception')
        print(_WITNESS_MARKER + json.dumps(detail, ensure_ascii=True))
