"""Exercise the shipped skill through native discovery and both chat compositions."""
from contextlib import chdir, redirect_stdout
import io
import json
import os
from pathlib import Path
import unittest
from unittest.mock import patch

from local_harness.deepseek_launch import launch
from local_harness.terminal_chat import run_terminal
from local_harness.thread_settings import save_thread, view_thread
from local_harness.skill_preflight import check_skill, list_skills, user_invocable_filesystem_skill
import test_tool_discovery as discovery
from test_web_images import run_web

ROOT = Path(__file__).resolve().parents[1]
ASSET = ROOT / 'scripts/deepseek_runtime/skills/research/SKILL.md'
LOCAL_VERIFICATION = 'verify and cite claims across documents or installments'
DIRECT_ANSWER = 'Answer directly from a sufficient supplied passage'
INVOCATION_CONDITION = 'if the current native catalog offers it and its instructions are absent'


@unittest.skipUnless(os.environ.get('QODE_TEST_DEEPSEEK') == '1', 'requires the private native runtime')
class NativeResearchSkillTests(unittest.TestCase):
    def setUp(self):
        self.fixture = discovery.NativeToolDiscoveryTests('runTest')
        self.fixture.setUp()
        self.addCleanup(self.fixture.doCleanups)
        self.root = self.fixture.root
        self.workspace = self.root / 'project/nested'
        self.workspace.mkdir(parents=True)
        (self.workspace.parent / '.git').mkdir()
        env = patch.dict(os.environ, {'DSH_AGENTS_HOME': str(self.root / 'empty-agents')})
        env.start()
        self.addCleanup(env.stop)
        os.environ.pop('DSH_BUNDLED_SKILL_DIR', None)
        self.body = ASSET.read_text().split('---', 2)[2].strip()

    def turn(self, prompt, *, load=False, session=None):
        first = len(self.fixture.requests)
        if load:
            self.fixture.responses = [[('skill', {'name': 'research'})]]
        errors = []
        def capture(channel, line):
            if channel == 'stdout':
                event = json.loads(line)
                if event.get('type') == 'session':
                    self.session = event['sessionId']
            elif channel == 'stderr':
                errors.append(line)
        with patch('local_harness.model_relay.ModelManager', return_value=self.fixture.manager):
            code = launch(self.fixture.config, web=False, prompt=prompt, json_events=True,
                          output=capture, workspace=str(self.workspace), session_id=session)
        self.assertEqual(code, 0, errors[-10:])
        return self.fixture.requests[first:]

    def test_catalog_then_on_demand_model_invocation(self):
        listing = list_skills(self.fixture.config, workspace=self.workspace)
        entry, = [s for s in listing['skills'] if s['name'] == 'research']
        self.assertEqual(entry['source'], 'bundled')
        self.assertEqual(entry['invocation'], {'modelInvocable': True, 'userInvocable': True})
        self.assertEqual(listing['coverage']['model_requests'], 0)
        plain, = self.turn('The report gives a departure time of 14:00 UTC. What time is departure?')
        plain_text = '\n'.join(m['content'] or '' for m in plain['messages'])
        self.assertIn('<available_skills>', plain_text)
        self.assertIn('- `research`: ' + entry['description'][:40], plain_text)
        self.assertIn(DIRECT_ANSWER, plain_text)
        self.assertNotIn(self.body, plain_text)
        first, second = self.turn('Compare the figures in the supplied reports and cite their original pages.', load=True)
        self.assertIn('skill', self.fixture.names(first))
        first_text = '\n'.join(m['content'] or '' for m in first['messages'])
        self.assertIn(LOCAL_VERIFICATION, first_text)
        self.assertIn(INVOCATION_CONDITION, first_text)
        self.assertNotIn(self.body, first_text)
        result, = [m['content'] for m in second['messages'] if m['role'] == 'tool']
        self.assertIn(self.body, result)
        self.assertEqual(self.fixture.fetches, [])

    def test_explicit_invocation_and_winning_override(self):
        prompt = '/research Compare the supplied sources.'
        first, = self.turn(prompt)
        self.assertTrue(any(self.body in m['content'] for m in first['messages']))
        for directory, source in [(self.root / 'state/deepseek/skills', 'user-dsh'),
                                  (self.workspace.parent / '.agents/skills', 'project-agents')]:
            bundle = directory / 'research'
            bundle.mkdir(parents=True)
            path = bundle / 'SKILL.md'
            body = f'Unique private {source} method.'
            path.write_text(f'---\nname: research\ndescription: {source} override\n---\n\n{body}\n')
            info = check_skill(self.fixture.config, 'research', workspace=self.workspace)
            self.assertEqual(info['skill']['source'], source)
            self.assertTrue(user_invocable_filesystem_skill(self.fixture.config, 'research', workspace=self.workspace))
            first, = self.turn(prompt)
            self.assertTrue(any(body in m['content'] for m in first['messages']))
            self.assertFalse(any(self.body in m['content'] for m in first['messages']))
        first, second = self.turn('Use the research skill.', load=True)
        self.assertTrue(any(body in m['content'] for m in second['messages'] if m['role'] == 'tool'))
        path.write_text('---\nname: research\ndescription: Disabled override\n'
                        'disable-model-invocation: true\nuser-invocable: false\n---\n\n' + body)
        self.assertFalse(user_invocable_filesystem_skill(self.fixture.config, 'research', workspace=self.workspace))
        first, = self.turn(prompt)
        self.assertFalse(any(body in m['content'] or self.body in m['content'] for m in first['messages']))
        self.assertFalse(any('- `research`:' in m['content'] for m in first['messages']))
        first, second = self.turn('Compare figures across the supplied reports.', load=True)
        self.assertFalse(any('- `research`:' in m['content'] for m in first['messages']))
        results = [m['content'] for m in second['messages'] if m['role'] == 'tool']
        self.assertTrue(any('not available for model invocation' in result for result in results))
        self.assertFalse(any(body in result or self.body in result for result in results))

    def test_interactive_terminal_routes_a_leading_skill_gesture_to_native(self):
        answers = iter(['/research Compare these sources.', '/exit'])
        with chdir(self.workspace), redirect_stdout(io.StringIO()), \
                patch('local_harness.model_relay.ModelManager', return_value=self.fixture.manager):
            code = run_terminal(self.fixture.config, ask=lambda _: next(answers))
        self.assertEqual(code, 0)
        first, = self.fixture.requests
        self.assertTrue(any(self.body in (m.get('content') or '') for m in first['messages']))

    def test_configured_native_bundle_root_overrides_qode_fallback(self):
        directory = self.root / 'custom-bundle'
        (directory / 'research').mkdir(parents=True)
        marker = 'Read the host-selected research method.'
        (directory / 'research/SKILL.md').write_text(
            '---\nname: research\ndescription: Custom host bundle\n---\n\n' + marker)
        with patch.dict(os.environ, {'DSH_BUNDLED_SKILL_DIR': str(directory)}):
            definition = check_skill(self.fixture.config, 'research', workspace=self.workspace)['skill']
            self.assertEqual(definition['source'], 'bundled')
            self.assertEqual(definition['description'], 'Custom host bundle')
            first, = self.turn('/research Compare these sources.')
        self.assertTrue(any(marker in m['content'] for m in first['messages']))
        self.assertFalse(any(self.body in m['content'] for m in first['messages']))

    def test_compaction_republishes_catalog_and_explicit_reload_reads_current_winner(self):
        first, second = self.turn('Use the research skill to compare records.', load=True)
        self.assertTrue(any(self.body in m['content'] for m in second['messages'] if m['role'] == 'tool'))
        session = self.session
        for index in range(5):
            self.turn(f'Working note {index}. ' + 'navigation waypoint ' * 1200, session=session)
        record = view_thread(self.fixture.config, session)
        save_thread(self.fixture.config, session,
                    {**record['settings'], 'context_tokens': 12288, 'max_output_tokens': 512}, record['revision'])
        self.turn('Continue from the working notes.', session=session)
        compacted = self.fixture.requests[-1]['messages']
        self.assertIn('<compacted-summary>', json.dumps(compacted))
        self.assertFalse(any(self.body in (m.get('content') or '') for m in compacted))
        first, = self.turn('Continue the existing task.', session=session)
        self.assertTrue(any('research' in (m.get('content') or '') and '<available_skills>' in (m.get('content') or '')
                            for m in first['messages'] if m['role'] == 'user'))
        # The small test window triggered a replacement. Give the reload of the
        # new skill body room without initiating another compaction.
        compacted_record = view_thread(self.fixture.config, session)
        save_thread(self.fixture.config, session, record['settings'], compacted_record['revision'])
        bundle = self.workspace.parent / '.agents/skills/research'
        bundle.mkdir(parents=True)
        description = 'Current project-specific research procedure.'
        body = 'Current project procedure contains the archived retention fixture.'
        (bundle / 'SKILL.md').write_text(f'---\nname: research\ndescription: {description}\n---\n\n{body}\n')
        first, second = self.turn('Load the research instructions again.', session=session, load=True)
        self.assertTrue(any(description in (m.get('content') or '') for m in first['messages']))
        self.assertFalse(any(body in (m.get('content') or '') for m in first['messages']))
        self.assertTrue(any(body in (m.get('content') or '') for m in second['messages'] if m['role'] == 'tool'))
        self.assertFalse(any(self.body in (m.get('content') or '') for m in second['messages']))

    @unittest.skipUnless(os.environ.get('QODE_TEST_BROWSER') == '1', 'requires isolated native web browser')
    def test_standard_web_explicit_skill_reaches_the_first_model_request(self):
        run_web(self.fixture, False, prompt='/research Compare these sources and reply DISCOVERY_DONE.')
        first, = self.fixture.requests
        self.assertTrue(any(self.body in m['content'] for m in first['messages']))
        self.assertFalse(any(m['role'] == 'tool' for m in first['messages']))


    @unittest.skipUnless(os.environ.get('QODE_TEST_BROWSER') == '1', 'requires isolated native web browser')
    def test_standard_web_model_tool_loads_skill_on_demand(self):
        self.fixture.responses = [[('skill', {'name': 'research'})]]
        run_web(self.fixture, False, prompt='Compare the figures in the supplied reports and cite their original pages.')
        first, second = self.fixture.requests
        self.assertIn('skill', self.fixture.names(first))
        first_text = '\n'.join(m['content'] or '' for m in first['messages'])
        self.assertIn(LOCAL_VERIFICATION, first_text)
        self.assertIn(DIRECT_ANSWER, first_text)
        self.assertIn(INVOCATION_CONDITION, first_text)
        self.assertNotIn(self.body, first_text)
        result, = [m['content'] for m in second['messages'] if m['role'] == 'tool']
        self.assertIn(self.body, result)


if __name__ == '__main__':
    unittest.main()
