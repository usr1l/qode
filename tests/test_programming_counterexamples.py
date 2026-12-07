"""Regression coverage for opt-in, sandbox-reproduced retry evidence."""
from contextlib import redirect_stdout
import hashlib
import io
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from benchmarks.programming import counterexamples as ce
from benchmarks.programming import run
from benchmarks.programming.fixtures import CASES, suite_hash, test_source
from local_harness import programming_checks
from scripts import check_contract


LRU = '''from collections import OrderedDict
class LRUCache:
    def __init__(self, capacity):
        self.cap, self.data = capacity, OrderedDict()
    def put(self, key, value):
        if key not in self.data: self.data[key] = value
        self.data.move_to_end(key)
        if len(self.data)>self.cap: self.data.popitem(last=False)
    def get(self, key):
        if key not in self.data: return -1
        self.data.move_to_end(key)
        return self.data[key]
'''
WINDOW = '''class Solution:
    def minWindow(self, s, t):
        return 'BANC' if t=='ABC' else s[:1]
'''


class CounterexampleTests(unittest.TestCase):
    def freeze(self, folder, case, code):
        p=Path(folder)
        candidate, tests = p/'solution.py', p/'test_solution.py'
        candidate.write_text(code)
        tests.write_text(test_source(case))
        original = programming_checks.check_python(candidate,tests)
        if original['status']=='unavailable':
            self.skipTest('Isolated Python unavailable')
        return candidate, tests, original

    def test_lru_and_window_reproduce_the_exact_failing_case(self):
        for number,code,expected in [
            ('146',LRU,'Reproduced failing operation prefix: LRUCache(1); put(1, 1); put(1, 2); get(1). The final get(1) returned 1. Expected 2.'),
            ('76',WINDOW,'Reproduced failing input: minWindow("a", "aa") returned "a". Expected "".')]:
            with self.subTest(number=number),tempfile.TemporaryDirectory() as folder:
                candidate,tests,grade=self.freeze(folder,CASES[number],code)
                result=ce.counterexample(CASES[number],candidate,tests,grade)
                self.assertEqual(result['feedback'],expected)
                self.assertEqual(result['test'],'test_contract_001')
                self.assertEqual(result['candidate_sha256'],hashlib.sha256(candidate.read_bytes()).hexdigest())
                self.assertEqual(result['tests_sha256'],hashlib.sha256(tests.read_bytes()).hexdigest())
                self.assertTrue(result['replay_receipt_valid'])
                self.assertNotEqual(result['tests_sha256'],result['replay_tests_sha256'])
                unsigned={k:v for k,v in result.items() if k!='evidence_sha256'}
                digest=hashlib.sha256(json.dumps(unsigned,sort_keys=True,separators=(',',':')).encode()).hexdigest()
                self.assertEqual(result['evidence_sha256'],digest)
                self.assertNotIn('test_solution.py',ce.feedback_text(grade,result))

    def test_state_ordinal_disambiguates_repeated_method_expected_value(self):
        case={'number':'fixture','method':'Counter','mode':'state','statement':'fixture',
              'checks':[([0],[('put',[4],None),('get',[],4),('put',[3],None),('get',[],4),('get',[],4)])]}
        source='class Counter:\n def __init__(self,x): self.x=x\n def put(self,x): self.x=x\n def get(self): return self.x\n'
        with tempfile.TemporaryDirectory() as folder:
            candidate,tests,g=self.freeze(folder,case,source)
            report=ce.counterexample(case,candidate,tests,g)
            self.assertEqual(report['operation_index'],3)
            self.assertIn('put(4); get(); put(3); get().',report['feedback'])
            self.assertEqual((report['actual'],report['expected']),(3,4))

    def test_rejects_changed_files_nonmatching_assertions_and_custom_unittest(self):
        with tempfile.TemporaryDirectory() as folder:
            case=CASES['76']; candidate,tests,grade=self.freeze(folder,case,WINDOW)
            changed={**grade,'output':grade['output'].replace("'a' != ''","'q' != ''")}
            self.assertIsNone(ce.counterexample(case,candidate,tests,changed))
            candidate.write_text(WINDOW+'# new bytes\n')
            self.assertIsNone(ce.counterexample(case,candidate,tests,grade))
            candidate.write_text(WINDOW)
            tests.write_text(tests.read_text()+'# different fixture\n')
            modified={**grade,'tests_sha256':hashlib.sha256(tests.read_bytes()).hexdigest()}
            self.assertIsNone(ce.counterexample(case,candidate,tests,modified))

    def test_fallback_for_properties_exceptions_timeouts_and_oversize_values(self):
        with tempfile.TemporaryDirectory() as folder:
            case=CASES['76']; candidate,tests,grade=self.freeze(folder,case,WINDOW)
            for number in ('210','5','49','15'):
                self.assertFalse(ce.eligible(CASES[number]))
                self.assertIsNone(ce.counterexample(CASES[number],candidate,tests,grade))
            with patch.object(ce,'check_python',return_value={'status':'passed','receipt_valid':False}):
                self.assertIsNone(ce.counterexample(case,candidate,tests,grade))
            self.assertIsNone(ce.counterexample(case,candidate,tests,{**grade,'timed_out':True}))
            candidate,tests,grade=self.freeze(folder,case,'class Solution:\n def minWindow(self,*args): raise KeyError("failed")\n')
            self.assertIsNone(ce.counterexample(case,candidate,tests,grade))
            self.assertNotIn('Traceback',ce.feedback_text(grade))
            candidate,tests,grade=self.freeze(folder,case,'class Solution:\n def minWindow(self,*args): return "x"*5000\n')
            self.assertIsNone(ce.counterexample(case,candidate,tests,grade))
            prefix=[('put',[1],None)]*13
            over={'mode':'state','method':'Cache','checks':[([1],prefix)]}
            self.assertIsNone(ce._example(over,0,{'index':12,'actual':4,'expected':None,'method':'put'}))

    def test_runner_preserves_default_feedback_bytes_and_adds_only_one_verified_example(self):
        case=CASES['76']
        capture=SimpleNamespace(final_text=chr(96)*3+'python\n'+WINDOW+chr(96)*3,final_seen=True,session='id',
                                infrastructure_error=None,request_budget_exhausted=False,tools_completed=0,
                                tools_failed=0,denied=0,approvals=0,snapshot={})
        for mode in ('legacy','counterexample'):
            with self.subTest(mode=mode),tempfile.TemporaryDirectory() as temp,patch.object(
                    run.EvaluationRun,'turn',return_value=(capture,0,{'requests':[]})),redirect_stdout(io.StringIO()):
                folder=Path(temp)/'turn'
                options={} if mode=='legacy' else {'feedback_mode':mode}
                row=run.run_case(SimpleNamespace(),{'profile':{},'model_instance_id':'fake'},case,folder,
                                 skill=False,budget=2,revisions=1,response_format='solve',**options)
                grade=row['attempts'][0]['grade']
                if grade['status']=='unavailable':self.skipTest('Isolated Python unavailable')
                second=(folder/'attempt-1/prompt.txt').read_text()
                prefix=('Independent contract checks failed. Return the entire corrected implementation in ONE fenced python block. '
                        'Answer in chat without tools. Explain the correction briefly. Independent feedback:\n')
                if mode=='legacy':
                    self.assertEqual(second,prefix+grade['output'][-4500:])
                    self.assertNotIn('counterexample',row['attempts'][0])
                else:
                    item=row['attempts'][0]['counterexample']
                    self.assertEqual(second,prefix+'Independent check test_contract_001 failed.\n'+item['feedback'])
                    self.assertNotIn('counterexample',row['attempts'][1])
                self.assertFalse(row['first_attempt_passed'])

    def test_known_contract_checker_and_custom_checks_remain_distinct(self):
        with tempfile.TemporaryDirectory() as temp:
            candidate,tests,base=self.freeze(temp,CASES['76'],WINDOW)
            for flags,verified in [(['--contract-case','76'],True),(['--tests',str(tests)],False)]:
                with patch('sys.argv',['check','--candidate',str(candidate),*flags]),redirect_stdout(io.StringIO()) as output:
                    command = check_contract.main if verified else programming_checks.main
                    self.assertEqual(command(),1)
                result=json.loads(output.getvalue())
                self.assertEqual(result['tests_sha256'],base['tests_sha256'])
                self.assertEqual('counterexample' in result,verified)
                if verified:
                    self.assertEqual(result['counterexample']['actual'],'a')
                    self.assertNotIn('output',result)

    def test_import_diagnostic_matches_both_public_paths_without_revealing_fixtures(self):
        case = CASES['312']
        code = "class Solution:\n    def maxCoins(self, nums: List[int]) -> int: return 0\n"
        capture = SimpleNamespace(final_text=chr(96)*3+'python\n'+code+chr(96)*3, final_seen=True,
                                  session='id', infrastructure_error=None, request_budget_exhausted=False,
                                  tools_completed=0, tools_failed=0, denied=0, approvals=0, snapshot={})
        with tempfile.TemporaryDirectory() as temp, patch.object(
                run.EvaluationRun, 'turn', return_value=(capture, 0, {'requests':[]})), redirect_stdout(io.StringIO()):
            candidate, _, _ = self.freeze(temp, case, code)
            checked = ce.check_contract_case(candidate, case)
            folder = Path(temp)/'turn'
            row = run.run_case(SimpleNamespace(), {'profile':{},'model_instance_id':'fake'}, case, folder,
                               skill=False, budget=2, revisions=1, response_format='solve', feedback_mode='counterexample')
            first = row['attempts'][0]
            diagnostic = first['import_diagnostic']
            self.assertEqual(diagnostic, checked['import_diagnostic'])
            self.assertEqual((diagnostic['identifier'], diagnostic['kind']), ('List','candidate_import_name_error'))
            self.assertTrue(diagnostic['replay_receipt_valid'])
            self.assertIsNone(first['counterexample'])
            self.assertIsNone(checked['counterexample'])
            self.assertEqual(checked['status'],'failed')
            self.assertIn("'checks':", first['grade']['output'])
            for shown in ((folder/'attempt-1/prompt.txt').read_text(), checked['failure_summary']):
                self.assertIn("NameError because 'List' was undefined", shown)
                for hidden in ('/workspace/', "'checks':", 'install_tests(', '167', 'Traceback'):
                    self.assertNotIn(hidden, shown)

    def test_import_diagnostic_rejects_misleading_names_and_unsupported_failures(self):
        case = CASES['312']
        with tempfile.TemporaryDirectory() as temp:
            code = 'class Solution:\n def maxCoins(self, nums: List[int]): return 0\n'
            source, tests, grade = self.freeze(temp, case, code)
            wrong = {**grade, 'output':grade['output'].replace("name 'List' is not defined", "name 'Other' is not defined")}
            self.assertIsNone(ce.import_diagnostic(case, source, tests, wrong))
            self.assertIsNone(ce.import_diagnostic(case, source, tests, {**grade, 'output':grade['output'][:120]}))
            self.assertIsNone(ce.import_diagnostic(case, source, tests, {**grade, 'tests_sha256':'0'*64}))
            for expression in ("raise NameError(\"name 'List' is not defined\", name='List')",
                               'class Solution:\n def maxCoins(self, nums): return missing_runtime_name',
                               'class Solution(:'):
                source, tests, grade = self.freeze(temp, case, expression)
                self.assertNotIn('import_diagnostic', ce.failure_evidence(case,source,tests,grade))

    def test_opt_in_repair_prompt_uses_checked_source_and_protects_other_checks(self):
        from benchmarks.programming.repair_prompts import repair_prompt
        case=CASES['138']
        bad='class Solution:\n def copyRandomList(self, head):\n  return None.next\n'
        with tempfile.TemporaryDirectory() as folder:
            candidate, _, _ = self.freeze(folder,case,bad)
            with patch('sys.argv',['check','--candidate',str(candidate),'--contract-case','138','--repair-prompt']), redirect_stdout(io.StringIO()) as stream:
                self.assertEqual(check_contract.main(),1)
            result=json.loads(stream.getvalue())
            prompt=result['repair_prompt']
            self.assertIn('Previous code at line 3: return None.next',prompt)
            self.assertIn(result['runtime_diagnostic']['feedback'],prompt)
            self.assertNotIn('install_tests(',prompt)
            self.assertNotIn('/workspace/',prompt)
            editing=repair_prompt(case,candidate,result,style='edit')
            self.assertIn('Previous submitted implementation:',editing)
            self.assertIn(bad.strip(),editing)
            self.assertNotIn('install_tests(',editing)
            self.assertIsNone(repair_prompt(case,candidate,{'status':'passed'}))
            candidate.write_text(bad+'# changed\n')
            self.assertIsNone(repair_prompt(case,candidate,result))

    def test_incomplete_repair_restarts_in_a_fresh_session_with_the_required_interface(self):
        capture=SimpleNamespace(final_text=chr(96)*3+'python\ntemporary = 7\n'+chr(96)*3, final_seen=False,
            session='partial-session', infrastructure_error=None,request_budget_exhausted=False,tools_completed=0,
            tools_failed=0,denied=0,approvals=0,snapshot={})
        with tempfile.TemporaryDirectory() as tmp, patch.object(run.EvaluationRun,'turn',
                return_value=(capture,1,{'requests':[]})) as turn, redirect_stdout(io.StringIO()):
            folder=Path(tmp)/'case'
            row=run.run_case(SimpleNamespace(),{'profile':{},'model_instance_id':'fixture'},CASES['76'],
                folder,skill=False,budget=2,revisions=1,response_format='solve',feedback_mode='counterexample')
            if row['status']=='infrastructure-error':self.skipTest('Isolated Python unavailable')
            self.assertIsNone(turn.call_args_list[1].kwargs['session'])
            prompt=(folder/'attempt-1/prompt.txt').read_text()
            self.assertIn('minWindow',prompt)
            self.assertNotIn('temporary = 7',prompt)
            self.assertIn('Do not call tools',prompt)

    def test_repair_notes_route_paraphrases_and_skip_partial_or_ambiguous_matches(self):
        from benchmarks.programming.repair_prompts import matching_pattern
        selected=matching_pattern('Clone these nodes, preserving all random links.')
        self.assertIn('Copy nodes with cross-references',selected)
        self.assertNotIn('burst',selected)
        self.assertIsNone(matching_pattern('Reverse an entire linked list.'))
        self.assertIsNone(matching_pattern('Clone nodes with random pointers, then reverse groups of nodes.'))
        self.assertIsNone(matching_pattern('Explain binary search.'))

    def test_runtime_diagnostic_reports_candidate_line_and_one_input(self):
        case=CASES['138']
        code='class Solution:\n def copyRandomList(self,head):\n  tail=None\n  return tail.next\n'
        with tempfile.TemporaryDirectory() as folder:
            source,tests,grade=self.freeze(folder,case,code)
            result=ce.failure_evidence(case,source,tests,grade)['runtime_diagnostic']
            self.assertEqual((result['exception'],result['line']),('AttributeError',4))
            self.assertTrue(result['replay_receipt_valid'])
            self.assertIn('.next on None',result['feedback'])
            self.assertEqual(result['arguments'],case['checks'][0][0])
            cli=ce.check_contract_case(source,case)
            self.assertIn(result['feedback'],cli['failure_summary'])
            self.assertNotIn('Traceback',cli['failure_summary'])
            fake={**grade,'output':grade['output'].replace('/workspace/solution.py','/workspace/other.py')}
            self.assertIsNone(ce.runtime_diagnostic(case,source,tests,fake))
            self.assertIsNone(ce.runtime_diagnostic(case,source,tests,{**grade,'timed_out':True}))
            changed={**grade,'output':grade['output'].replace('line 4, in copyRandomList','line 3, in copyRandomList')}
            self.assertIsNone(ce.runtime_diagnostic(case,source,tests,changed))
            source.write_text(code+'# changed after grading\n')
            self.assertIsNone(ce.runtime_diagnostic(case,source,tests,grade))

    def test_unordered_results_report_normalized_values_with_multiplicity(self):
        case={'number':'test','method':'words','statement':'return words','norm':'sort',
              'checks':[([['z','a']],['z','a','a'])]}
        with tempfile.TemporaryDirectory() as folder:
            source,tests,grade=self.freeze(folder,case,'class Solution:\n def words(self,words): return words\n')
            report=ce.check_contract_case(source,case)
            self.assertEqual(report['counterexample']['actual'],['a','z'])
            self.assertEqual(report['counterexample']['expected'],['a','a','z'])
            self.assertIn('after sorting',report['failure_summary'])
            good='class Solution:\n def words(self,words): return ["a","z","a"]\n'
            source.write_text(good)
            self.assertEqual(ce.check_contract_case(source,case)['status'],'passed')

    def test_linked_result_uses_reachable_values_instead_of_heap_addresses(self):
        case=CASES['25']
        broken='class Solution:\n def reverseKGroup(self,head,k):\n  if head: head.next=None\n  return head\n'
        with tempfile.TemporaryDirectory() as folder:
            source,tests,g=self.freeze(folder,case,broken)
            d=ce.check_contract_case(source,case)['linked_result_diagnostic']
            self.assertEqual(d['actual'],[1])
            self.assertEqual(d['expected'],case['checks'][0][1])
            self.assertTrue(d['replay_receipt_valid'])
            self.assertIn('Reachable node values',d['feedback'])
            self.assertIsNone(ce.linked_result_diagnostic(case,source,tests,{**g,'timed_out':True}))

    def test_order_diagnostic_accepts_any_valid_alphabet(self):
        case=dict(CASES['269'],checks=[([['ja','jb','ka','kb']],True)])
        with tempfile.TemporaryDirectory() as folder:
            source,tests,g=self.freeze(folder,case,'class Solution:\n def alienOrder(self,words): return ""\n')
            result=ce.check_contract_case(source,case)
            self.assertEqual(result['order_diagnostic']['actual'],'')
            self.assertIn('a valid order',result['failure_summary'])
            for order in ('jabk','ajkb'):
                source.write_text(f'class Solution:\n def alienOrder(self,words): return {order!r}\n')
                self.assertEqual(ce.check_contract_case(source,case)['status'],'passed')

    def test_frozen_suite_identity_and_declared_coverage(self):
        self.assertEqual(suite_hash(),'96a8dec3b34daca5d729b4efa813ea0888f894174b89f621f7ad82f01816a845')
        supported=[case for case in CASES.values() if ce.eligible(case)]
        self.assertEqual((len(supported),sum(len(case['checks']) for case in supported)),(109,1074))


if __name__ == '__main__':
    unittest.main()
