import unittest

from benchmarks.programming.inline_answers import select_candidate


class InlineAnswerTests(unittest.TestCase):
    case = {'number': '1', 'method': 'twoSum'}
    primary = '```python\nclass Solution:\n    def twoSum(self, nums, target):\n        return [0, 1]\n```'
    alternate = primary.replace('[0, 1]', '[1, 0]')
    fragment = '```python\nfor i in range(3): print(i)\n```'

    def test_selects_primary_from_actual_worked_answer_structure(self):
        answer = (self.fragment + '\n## Complete Solution\n' + self.primary +
                  '\n## Alternative\n' + self.alternate)
        source, reason = select_candidate(answer, self.case)
        self.assertIn('return [0, 1]', source)
        self.assertEqual(reason, 'explicitly labeled primary implementation')

    def test_ambiguous_answer_cannot_select_by_test_success(self):
        source, reason = select_candidate(self.primary+'\n'+self.alternate, self.case)
        self.assertIsNone(source)
        self.assertIn('ambiguous', reason)

    def test_only_matching_interface_among_examples(self):
        source, reason = select_candidate(self.fragment+'\n'+self.primary, self.case)
        self.assertIn('class Solution:', source)
        self.assertIn('unique', reason)
