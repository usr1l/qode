"""Check independent graders accept fixes and reject the supplied defects."""
from pathlib import Path
import tempfile
import unittest

from efficiency_fixtures import FIXTURES, fixture


class EfficiencyFixtureTests(unittest.TestCase):
    def test_exact_and_json_reject_extra_prose_and_wrong_answers(self):
        self.assertTrue(fixture('exact').grade('EFFICIENCY_OK', '.')['passed'])
        self.assertFalse(fixture('exact').grade('EFFICIENCY_OK extra', '.')['passed'])
        self.assertTrue(fixture('extraction').grade('["K4", "A2"]', '.')['passed'])
        self.assertFalse(fixture('extraction').grade('["A2", "K4"]', '.')['passed'])
        self.assertFalse(fixture('extraction').grade('```json\n["K4", "A2"]\n```', '.')['passed'])
        self.assertFalse(fixture('arithmetic').grade('3902', '.')['passed'])

    def test_repair_graders_reject_originals_and_accept_correct_behavior(self):
        fixes = {
            'repair_bounds': {'ranges.py': 'def inclusive(start, end):\n    return list(range(start, end + 1))\n'},
            'repair_multi': {'pricing.py': 'def total_cents(items):\n    return sum(p*q for p,q in items)\n',
                             'cart.py': 'from pricing import total_cents\ndef receipt(items):\n    return {"count":sum(q for p,q in items),"total_cents":total_cents(items)}\n'},
            'repair_held_out': {'textutil.py': 'def nonempty_lines(text):\n    return [line.strip() for line in text.splitlines() if line.strip()]\n'},
        }
        for name, files in fixes.items():
            with self.subTest(name=name), tempfile.TemporaryDirectory() as directory:
                task = fixture(name)
                task.prepare(directory)
                self.assertFalse(task.grade('Fixed.', directory)['passed'])
                for path, text in files.items():
                    (Path(directory) / path).write_text(text)
                self.assertTrue(task.grade('Fixed.', directory)['passed'])

    def test_registry_has_held_out_coverage_and_reproducible_files(self):
        self.assertEqual(len({task.name for task in FIXTURES}), len(FIXTURES))
        self.assertEqual(sum(task.held_out for task in FIXTURES), 3)
        with tempfile.TemporaryDirectory() as directory:
            task = fixture('large_evidence')
            task.prepare(directory)
            lines = (Path(directory) / 'ledger.txt').read_text().splitlines()
            self.assertEqual([line for line in lines if line.startswith('APPROVED')],
                             ['APPROVED FIRST', 'APPROVED MIDDLE', 'APPROVED LAST'])


if __name__ == '__main__':
    unittest.main()
