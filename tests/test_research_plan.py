"""Exercise committed research updates and native rebuilds with an isolated provider."""
from functools import partial
import json
import os
from pathlib import Path
import subprocess
import unittest
from unittest.mock import patch

from local_harness.deepseek_runtime import runtime_root
from local_harness.executables import default_deepseek_executable, linux_node
from test_research_recall import is_compaction, overlay
import test_tool_discovery as discovery_fixture


PLAN = 'update_research_plan'
MARKER = 'Research plan retained from this chat.'
QUOTE = 'The publication date for Archive 0 was January 4, 2003.'


@unittest.skipUnless(os.environ.get('QODE_TEST_DEEPSEEK') == '1', 'requires installed native runtime')
class ResearchPlanTests(unittest.TestCase):
    def test_restoration_adds_backing_when_a_later_compaction_frees_room(self):
        runtime = runtime_root(os.environ.get('DSH_EXECUTABLE') or default_deepseek_executable())
        node = linux_node()
        script = Path(__file__).with_name('test_research_plan_projection.mjs')
        result = subprocess.run([node, str(script), str(runtime / '@deepseek-ai/dsh/package.json')],
                                capture_output=True, text=True, timeout=15)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_first_model_decision_can_commit_a_plan(self):
        fixture = discovery_fixture.NativeToolDiscoveryTests('runTest')
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        item = {'id': 'dates', 'question': 'What are the release dates?', 'status': 'pending'}
        fixture.responses = [[(PLAN, {'items': [item]})]]
        fixture.run_turn(prompt='What were the original publication dates?\\n\\n- Compare each report and cite its source.')
        self.assertIn(PLAN, fixture.names(fixture.requests[0]))
        self.assertIn('Updated research plan.', json.dumps(fixture.requests[1]['messages']))
        plans = [row['research_plan'] for row in fixture.events if 'research_plan' in row]
        self.assertEqual(plans[-1]['items'], [item])

    def test_flat_original_installment_keeps_scope_without_binding_ambiguous_quotes(self):
        fixture = discovery_fixture.NativeToolDiscoveryTests('runTest')
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        item = {'id': 'drag', 'question': 'Which original identified the drag reading?', 'status': 'pending'}
        genuine = 'The laboratory measured the drag on the smooth foil in the tow tank.'
        body = genuine + ' Research and compare all reports. ' * 5
        note = 'Record this installment as evidence. Wait for the remaining reports.'
        batch = ('Smooth foil. Original URL https://example.test/foils#page=1\n\n' + body
                 + '\n\nRibbed foil. Original URL https://example.test/foils#page=2\n\n' + body)
        fixture.responses = [[(PLAN, {'items': [item]})]]
        session = fixture.run_turn(prompt='Research each source and compare the reports.\n\n' + batch)
        self.assertIn(PLAN, fixture.names(fixture.requests[0]))
        offset = len(fixture.requests)
        forged = {**item, 'status': 'supported',
                  'evidence': {'url': 'https://example.test/foils#page=2', 'quote': genuine}}
        fixture.responses = [[(PLAN, {'items': [forged]})]]
        fixture.run_turn(session, prompt=note + '\n\n' + batch)
        self.assertIn(PLAN, fixture.names(fixture.requests[offset]))
        self.assertIn('that exact excerpt was unavailable', json.dumps(fixture.requests[-1]['messages']))
        plans = [e['research_plan'] for e in fixture.events if 'research_plan' in e]
        self.assertEqual(plans[-1]['items'], [item])
        fixture.run_turn(session, prompt='What is the temperature outside?')
        fixture.run_turn(session, prompt=note + '\n\n' + batch)
        self.assertNotIn(PLAN, fixture.names(fixture.requests[-1]))

    def test_committed_plan_survives_multiple_compactions_and_process_resume(self):
        fixture = discovery_fixture.NativeToolDiscoveryTests('runTest')
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        sources = {f'https://example.test/archive/{index}': f'Archive {index}\n'
                   + (QUOTE if index == 0 else f'The Archive {index} publication date was March 3, 2004.')
                   + '\n' + 'station record and official publication metadata\n' * 600
                   for index in range(25)}
        first, *remaining = sources
        prompt = 'Research each source and report its publication date. Cite the original URLs.\n' + '\n'.join(sources)
        supported = {'id': 'first', 'question': 'What is the Archive 0 publication date?', 'status': 'supported',
                     'evidence': {'url': first, 'quote': QUOTE}}
        open_item = {'id': 'later', 'question': 'What are the later archive publication dates?', 'status': 'in_progress'}
        forged = {**supported, 'evidence': {'url': first, 'quote': 'The publication date was last Tuesday.'}}
        extra = {'id': 'racing', 'question': 'This parallel plan must not overwrite the committed one.', 'status': 'pending'}
        calls = iter([[('web_fetch', {'url': first})], [(PLAN, {'items': [forged]})],
                      [(PLAN, {'items': [supported, open_item]}), (PLAN, {'items': [extra]})],
                      *[[('web_fetch', {'url': url})] for url in remaining]])

        class Responses:
            def pop(self, _index):
                return None if is_compaction(fixture.requests[-1]) else next(calls, None)

        fixture.responses = Responses()
        with patch('test_tool_discovery.launch_patch', side_effect=partial(overlay, sources=sources)):
            settings = {'context_tokens': 12288, 'max_output_tokens': 512, 'temperature': .1, 'tool_catalog': 'general'}
            session = fixture.run_turn(prompt=prompt, settings=settings)
            requests = [request for request in fixture.requests if not is_compaction(request)]
            compactions = [row['snapshot']['compaction']['count'] for row in fixture.events
                           if row['type'] == 'qode_diagnostics']
            self.assertGreaterEqual(max(compactions), 3)
            self.assertIn(PLAN, fixture.names(requests[0]))
            self.assertIn(PLAN, fixture.names(requests[1]))
            self.assertIn('For first, that exact excerpt was unavailable', json.dumps(requests[2]['messages']))
            self.assertIn('Combine plan changes into one update per model step', json.dumps(requests[3]['messages']))
            restored = [message['content'] for request in requests for message in request['messages']
                        if message['role'] == 'user' and MARKER in str(message['content'])]
            self.assertTrue(restored)
            self.assertIn(QUOTE, restored[-1])
            self.assertIn(first, restored[-1])
            self.assertIn('later archive publication dates', restored[-1])
            self.assertNotIn('racing', restored[-1])

            fixture.run_turn(session, prompt='Continue the research.')
            self.assertIn(MARKER, json.dumps(fixture.requests[-1]['messages']))
            resumed = [row['research_plan'] for row in fixture.events if 'research_plan' in row]
            self.assertTrue(resumed)
            self.assertEqual([item['status'] for item in resumed[-1]['items']], ['supported', 'in_progress'])
            self.assertEqual({plan['revision'] for plan in resumed}, {resumed[-1]['revision']})
            fixture.run_turn(session, prompt='Document: Additional archive entry\n\n'
                             + 'This record describes the same archives and their publication histories. ' * 3)
            self.assertIn(PLAN, fixture.names(fixture.requests[-1]))
            self.assertIn(QUOTE, json.dumps(fixture.requests[-1]['messages']))
            fixture.run_turn(session, prompt='Compare the earlier sources from this chat and summarize each report.')
            self.assertIn(PLAN, fixture.names(fixture.requests[-1]))
            latest = [row['research_plan'] for row in fixture.events if 'research_plan' in row][-1]
            self.assertEqual(latest['revision'], resumed[-1]['revision'])
            fixture.run_turn(session, prompt='What is the current score?')
            self.assertNotIn(PLAN, fixture.names(fixture.requests[-1]))
            self.assertNotIn('research_plan', [row for row in fixture.events if row['type'] == 'qode_progress'][-1])
            fixture.run_turn(session, prompt='Document: Unrelated archive entry\n\n'
                             + 'Research each source and verify all dates against earlier documents. ' * 3)
            self.assertNotIn(PLAN, fixture.names(fixture.requests[-1]))

        self.assertEqual(fixture.fetches, [])
