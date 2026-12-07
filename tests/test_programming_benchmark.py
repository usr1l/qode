from contextlib import redirect_stdout
import io
import json
import tempfile
from pathlib import Path
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from benchmarks.programming import run
from benchmarks.programming.inline_answers import solve_prompt

from benchmarks.programming.fixtures import CASES, contract_prompt, suite_hash, test_source
from local_harness.programming_checks import check_python


class ProgrammingBenchmarkTests(unittest.TestCase):
    def execute(self, number, source):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root/'solution.py').write_text(source)
            (root/'test_solution.py').write_text(test_source(CASES[str(number)]))
            result = check_python(root/'solution.py',root/'test_solution.py')
        if result['status']=='unavailable':
            self.skipTest('bubblewrap is unavailable')
        return result

    def test_suite_and_prompt_bind_exact_contract(self):
        self.assertEqual(len(CASES),150)
        self.assertGreater(sum(len(c['checks']) for c in CASES.values()),1000)
        self.assertEqual(len(suite_hash()),64)
        prompt = contract_prompt(CASES['1'], '/tmp/exercise')
        self.assertIn('/tmp/exercise/solution.py',prompt)
        self.assertIn('def twoSum(self, nums, target)',prompt)
        self.assertIn('complete worked solution',prompt)

    def test_solve_runner_reproduces_prompt_and_respects_lower_saved_limit(self):
        capture = SimpleNamespace(final_text='\x60\x60\x60python\nclass Solution: pass\n\x60\x60\x60',
                                  final_seen=True, session='session-id', infrastructure_error=None,
                                  request_budget_exhausted=False, tools_completed=0, tools_failed=0,
                                  denied=0, approvals=0, snapshot={})
        observed = {'model_key': 'another-local-model', 'model_instance_id': 'local-instance',
                    'profile': {'context_tokens': 32768, 'max_output_tokens': 384,
                                'temperature': .7, 'reasoning_effort': 'on', 'reasoning_budget_tokens': 96}}
        for saved, expected in ((384, 384), (4096, 768)):
            with self.subTest(saved=saved), tempfile.TemporaryDirectory() as temporary:
                observed['profile']['max_output_tokens'] = saved
                output = Path(temporary) / 'report'
                config = SimpleNamespace(state_dir=str(Path(temporary) / 'state'), model_service_node='/usr/bin/node')
                arguments = ['benchmark', '--execute-live', '--response-format', 'solve', '--output', str(output),
                             '--ids', '1,146', '--revisions', '0', '--temperature', '.1', '--reasoning-effort', 'off']
                with patch('sys.argv', arguments), patch.dict('os.environ'), \
                     patch.object(run.RuntimeConfig, 'from_env', return_value=config), \
                     patch.object(run, '_model_identity', return_value=observed), \
                     patch.object(run.EvaluationRun, 'turn', return_value=(capture, 0, {'requests': []})), \
                     patch.object(run, 'check_python', return_value={'status': 'passed'}), redirect_stdout(io.StringIO()):
                    self.assertEqual(run.main(), 0)
                report = json.loads((output / 'report.json').read_text())
                profile = report['effective_identity']['profile']
                self.assertEqual(report['observed_identity'], observed)
                self.assertEqual(profile['max_output_tokens'], expected)
                self.assertEqual(profile['temperature'], .1)
                self.assertEqual(profile['reasoning_effort'], 'off')
                self.assertNotIn('reasoning_budget_tokens', profile)
                self.assertEqual(observed['profile']['temperature'], .7)
                for number in ('1', '146'):
                    with self.subTest(number=number):
                        phase = output / number / 'attempt-0'
                        prompt = (phase / 'prompt.txt').read_text()
                        self.assertEqual(prompt, solve_prompt(CASES[number]))
                        self.assertEqual((phase / 'returned.py').read_text(), 'class Solution: pass\n')
                self.assertIn('def twoSum(self, nums, target)', solve_prompt(CASES['1']))
                self.assertIn('Use the exact classes and methods', solve_prompt(CASES['146']))

    def test_optional_model_pin_refuses_a_different_loaded_model(self):
        with tempfile.TemporaryDirectory() as temporary:
            config = SimpleNamespace(state_dir=str(Path(temporary) / 'state'), model_service_node='/usr/bin/node')
            args = ['benchmark', '--execute-live', '--output', str(Path(temporary)/'report'),
                    '--expected-model-key', 'other-model']
            with patch('sys.argv', args), patch.dict('os.environ'), \
                 patch.object(run.RuntimeConfig, 'from_env', return_value=config), \
                 patch.object(run, '_model_identity', return_value={'model_key': 'loaded-model'}), \
                 patch.object(run, 'run_case') as turn, self.assertRaisesRegex(ValueError, 'verified loaded model'):
                run.main()
            turn.assert_not_called()

    def test_unique_pair_fixtures_satisfy_their_declared_contract(self):
        from itertools import combinations
        for number in ('1','167'):
            for (values,target),expected in CASES[number]['checks']:
                pairs=[(i,j) for i,j in combinations(range(len(values)),2) if values[i]+values[j]==target]
                self.assertEqual(len(pairs),1,(number,values,target))
                base=1 if number=='167' else 0
                self.assertEqual(expected,[x+base for x in pairs[0]])

    def test_independent_pair_checks_accept_oracle_reject_reused_index(self):
        correct = ('class Solution:\n def twoSum(self,nums,target):\n'
                   '  for i in range(len(nums)):\n'
                   '   for j in range(i+1,len(nums)):\n'
                   '    if nums[i]+nums[j]==target:return [i,j]\n')
        self.assertEqual(self.execute(1,correct)['status'],'passed')
        wrong = ('class Solution:\n def twoSum(self,nums,target):\n'
                 '  for i,x in enumerate(nums):\n'
                 '   if target-x in nums:return [i,nums.index(target-x)]\n')
        self.assertEqual(self.execute(1,wrong)['status'],'failed')

    def test_clone_aliases_do_not_pass(self):
        self.assertEqual(self.execute(133,'class Solution:\n def cloneGraph(self,node):return node\n')['status'],'failed')
        self.assertEqual(self.execute(138,'class Solution:\n def copyRandomList(self,head):return head\n')['status'],'failed')

    def test_valid_order_is_not_required_to_match_one_reference_order(self):
        source=('class Solution:\n def findOrder(self,n,edges):\n'
                '  import itertools\n'
                '  for order in itertools.permutations(range(n)):\n'
                '   pos={x:i for i,x in enumerate(order)}\n'
                '   if all(pos[b]<pos[a] for a,b in edges):return list(order)\n'
                '  return []\n')
        self.assertEqual(self.execute(210,source)['status'],'passed')


if __name__=='__main__':
    unittest.main()
