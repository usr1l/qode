"""Exercise installed tutor-mode prompts, wire policies, timing and independent grading offline."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from benchmarks.programming import run, tutor_modes
from benchmarks.programming.fixtures import CASES
from benchmarks.programming.inline_answers import select_candidate
from local_harness.screenshot_ocr import tutor_prompt
from local_harness.tutor_instructions import answer_thread_settings, hint_thread_settings


class TutorBenchmarkTests(unittest.TestCase):
    def test_real_modes_use_cli_policy_and_record_only_committed_native_text(self):
        defaults = {'temperature': .18, 'context_tokens': 65536, 'max_output_tokens': 2048,
                    'reasoning_effort': 'medium', 'reasoning_budget_tokens': 256}
        observed = {'model_key':'example-local-model', 'model_instance_id':'fixture-instance', 'profile':defaults}
        policies = {'full':None, 'answer':answer_thread_settings, 'hint':hint_thread_settings}
        raw = 'class Solution:\n    def twoSum(self, nums, target):\n        return [0, 1]'
        for mode in tutor_modes.MODES:
            with self.subTest(mode=mode), tempfile.TemporaryDirectory() as tmp:
                folder = Path(tmp)
                output = folder/'evidence'
                config = SimpleNamespace(state_dir=str(folder/'state'), model_service_node='/usr/bin/node')
                args = ['benchmark','--execute-live','--ids','1','--response-format',mode,'--output',str(output)]
                if mode == 'hint':
                    args.extend(['--revisions','2'])
                answer = 'Which two values could add to the target?' if mode == 'hint' else raw
                expected = tutor_prompt(CASES['1']['statement'] + ' Use class Solution with method '
                                        'def twoSum(self, nums, target). Use Python 3.', [],
                                        hint=mode == 'hint', answer=mode == 'answer')
                clock = SimpleNamespace(value=0)
                def native(config, *, output, prompt, model_override, thread_settings, **kwargs):
                    self.assertEqual(prompt, expected)
                    self.assertIs(thread_settings, policies[mode])
                    self.assertEqual(model_override, 'fixture-instance')
                    send = lambda **event: output('stdout', json.dumps(event))
                    def stream(at, attempt, phase, **values):
                        clock.value=at
                        send(type='qode_stream',attempt=attempt,phase=phase,**values)
                    stream(.1,'draft','start')
                    stream(.2,'draft','delta',text='wrong')
                    stream(.3,'draft','end',committed=False)
                    stream(.4,'done','start')
                    stream(.5,'done','delta',text=' ')
                    send(type='reasoning',text='private thought')
                    stream(2,'done','delta',text=answer[:8])
                    stream(3,'done','delta',text=answer[8:])
                    stream(4,'done','end',committed=True)
                    clock.value=5
                    send(type='final',text=answer)
                    return 0
                def judge(candidate, tests):
                    self.assertEqual(candidate.read_text().rstrip(), raw)
                    self.assertIn('ContractChecks',tests.read_text())
                    clock.value=11
                    return {'status':'passed'}
                with patch('sys.argv',args), patch.dict('os.environ'), redirect_stdout(io.StringIO()), \
                     patch.object(run.RuntimeConfig,'from_env',return_value=config), \
                     patch.object(run,'_model_identity',return_value=observed), \
                     patch.object(run,'time', SimpleNamespace(monotonic=lambda:clock.value)), \
                     patch.object(run,'launch',side_effect=native) as launcher, \
                     patch.object(run,'check_python',side_effect=judge) as checker:
                    self.assertEqual(run.main(),0)
                report = json.loads((output/'report.json').read_text())
                self.assertEqual(report['observed_identity'], observed)
                self.assertEqual(report['tutor_mode'], mode)
                self.assertEqual(report['generation_overrides'], {})
                row, = report['results']
                receipt, = row['attempts']
                self.assertEqual(receipt['total_seconds'],5)
                self.assertEqual(receipt['first_visible_seconds'],2)
                self.assertEqual(receipt['manual_review'],'pending')
                self.assertEqual((output/'1/attempt-0/answer.txt').read_text(), answer)
                self.assertEqual(launcher.call_count,1)
                if mode == 'hint':
                    checker.assert_not_called()
                    self.assertEqual(row['status'],'review-pending')
                    self.assertIsNone(row['first_attempt_passed'])
                    self.assertIsNone(receipt['grade'])
                    self.assertFalse((output/'1/test_solution.py').exists())
                else:
                    checker.assert_called_once()
                    self.assertTrue(row['first_attempt_passed'])
                    self.assertEqual(row['status'],'passed')
                    self.assertEqual(receipt['elapsed_seconds'],11)

    def test_unfinished_hint_records_failed_turn_and_never_retries_or_judges(self):
        config = SimpleNamespace()
        identity = {'model_instance_id':'fixture', 'profile':{}}
        def native(_config, output, **unused):
            output('stdout',json.dumps({'type':'qode_stream','attempt':'draft','phase':'start'}))
            output('stdout',json.dumps({'type':'qode_stream','attempt':'draft','phase':'delta','text':'draft'}))
            return 1
        with tempfile.TemporaryDirectory() as tmp, redirect_stdout(io.StringIO()), \
             patch.object(run,'launch',side_effect=native) as launcher, patch.object(run,'check_python') as judge:
            row=run.run_case(config,identity,CASES['1'],Path(tmp)/'turn',skill=False,
                             budget=3,revisions=2,response_format='hint')
            self.assertEqual(row['status'],'failed')
            self.assertEqual(row['manual_review'],'no completed answer')
            self.assertIsNone(row['attempts'][0]['first_visible_seconds'])
            self.assertIsNone(row['attempts'][0]['grade'])
            self.assertEqual(launcher.call_count,1)
            judge.assert_not_called()

    def test_hint_preview_shows_exact_prompt_without_model_or_writes(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'unused'
            args=['benchmark','--ids','1,146','--response-format','hint','--output',str(path)]
            with patch('sys.argv',args), patch.object(run,'_model_identity') as model, redirect_stdout(io.StringIO()) as buf:
                self.assertEqual(run.main(),0)
            model.assert_not_called()
            self.assertFalse(path.exists())
            preview=json.loads(buf.getvalue())
            self.assertEqual(preview['model_requests'],0)
            self.assertEqual(preview['prompts']['146'],tutor_prompt(tutor_modes.question(CASES['146']),[],hint=True))

    def test_policy_resolves_local_capabilities_and_preserves_lower_profile(self):
        defaults={'max_output_tokens':100,'temperature':.6,'reasoning_effort':'auto'}
        allowed={'options':[{'value':'off'}]}
        for mode,expected in [('answer',100),('hint',100),('full',100)]:
            with self.subTest(mode=mode):
                policy=tutor_modes.thread_policy(mode,{'max_output_tokens':1024,'temperature':.1})
                profile=policy(defaults,allowed)
                self.assertEqual(profile['max_output_tokens'],expected)
                self.assertEqual(profile['temperature'],.1)
                self.assertEqual(profile['reasoning_effort'],'auto' if mode=='full' else 'off')
        self.assertEqual(tutor_modes.thread_policy('hint',{})(defaults,{})['reasoning_effort'],'auto')
        self.assertEqual(defaults['temperature'],.6)
        with_budget={**defaults,'reasoning_effort':'medium','reasoning_budget_tokens':80}
        full=tutor_modes.thread_policy('full',{'max_output_tokens':32})(with_budget,allowed)
        self.assertEqual(full['reasoning_effort'],'medium')
        self.assertEqual(full['reasoning_budget_tokens'],31)
        off=tutor_modes.thread_policy('full',{'reasoning_effort':'off'})(with_budget,allowed)
        self.assertNotIn('reasoning_budget_tokens',off)

    def test_unknown_or_mismatched_streams_do_not_claim_first_token(self):
        timing=tutor_modes.CommittedText()
        self.assertIsNone(timing.first_visible('unstreamed final'))
        for i,(phase,extra) in enumerate([('start',{}),('delta',{'text':'different'}),('end',{'committed':True})]):
            timing.observe({'type':'qode_stream','attempt':'a','phase':phase,**extra},i)
        self.assertIsNone(timing.first_visible('final content'))

    def test_tutor_plain_source_is_deterministic_and_legacy_behavior_is_unchanged(self):
        case=CASES['1']
        source='class Solution:\n def twoSum(self, nums, target): return [0,1]\n'
        neutral='XXX\n'+source+'XXX\n'
        neutral=neutral.replace('XXX',chr(96)*3)
        self.assertEqual(select_candidate(neutral,case,allow_plain=True)[0],source)
        self.assertIsNone(select_candidate(neutral+neutral,case,allow_plain=True)[0])
        self.assertIsNone(select_candidate(source.replace('twoSum','wrong'),case,allow_plain=True)[0])
        self.assertIsNone(select_candidate(source,case)[0])


if __name__ == '__main__':
    unittest.main()
