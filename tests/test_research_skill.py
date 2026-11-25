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
RETRIEVAL_MARKER = '[Qode research feedback]'
SAME_CONTENT = 'This retrieval returned the same content for '
UNREAD_LOCATIONS = 'Prior search results surfaced these untrusted locations without a recorded successful read:'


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

    def exercise_local_feedback(self, *, web):
        path = self.root / 'local-evidence.txt'
        path.write_text('first evidence\nsecond evidence\n')
        read = {'file_path': str(path), 'offset': 1, 'limit': 1}
        search = {'path': str(path), 'pattern': 'missing'}
        command = f'cd {self.root} && grep -n "missing" local-evidence.txt'
        bash = {'command': command + ' | head -30', 'description': 'Find the missing evidence'}
        bare = {**bash, 'command': command}
        self.fixture.responses = [
            [('load_tools', {'groups': ['coding']})],
            [('read', read)], [('read', {**read, 'offset': 2})], [('read', read)],
            [('grep', search)], [('grep', {**search, 'pattern': 'also missing'})],
            [('bash', bash)], [('bash', bash)], [('bash', bare)], [('bash', bare)],
        ]
        if web:
            run_web(self.fixture, False, prompt='Gather the local evidence and reply DISCOVERY_DONE.')
        else:
            self.fixture.run_turn(legacy_default=False)
            progress = [event for event in self.fixture.events if event.get('type') == 'qode_progress']
            self.assertTrue(any(event.get('action', '').startswith('Reading ') for event in progress))
            notes = [checkpoint['text'] for checkpoint in progress[-1]['checkpoints']
                     if checkpoint['kind'] == 'repeated']
            self.assertTrue(any(note.startswith(SAME_CONTENT) for note in notes), notes)
            self.assertIn('Two local retrievals in this same scope returned no evidence.', notes)
        self.assertEqual(len(self.fixture.requests), 11)
        results = [message['content'] for message in self.fixture.requests[-1]['messages']
                   if message['role'] == 'tool']
        self.assertEqual(len(results), 10)
        marker = '[Qode research feedback]'
        for index, expected in [(1, 'first evidence'), (2, 'second evidence'),
                                (4, 'No matches found'), (6, '(no output)'), (8, '[exit code: 1]')]:
            self.assertIn(expected, results[index])
            self.assertNotIn(marker, results[index])
        self.assertTrue(results[3].startswith(results[1]))
        self.assertIn(SAME_CONTENT, results[3])
        self.assertTrue(results[5].startswith(results[4]))
        self.assertIn('same scope returned no evidence', results[5])
        self.assertTrue(results[7].startswith(results[6]))
        self.assertIn('same local retrieval again returned no evidence', results[7])
        self.assertTrue(results[9].startswith(results[8]))
        self.assertIn('same local retrieval again returned no evidence', results[9])

    def test_headless_advises_on_local_retrieval_without_stopping_tools(self):
        self.exercise_local_feedback(web=False)

    @unittest.skipUnless(os.environ.get('QODE_TEST_BROWSER') == '1', 'requires isolated native web browser')
    def test_standard_web_advises_on_local_retrieval_without_stopping_tools(self):
        self.exercise_local_feedback(web=True)

    def exercise_unchanged_evidence(self, *, web):
        for name in ('north.txt', 'south.txt', 'east.txt'):
            (self.root / name).write_text('shared record\n' * 3)
        (self.root / 'listed').mkdir()
        for state in ('seen', 'unseen'):
            (self.root / 'listed' / f'listed-{state}.txt').write_text('first detail\nsecond detail\nunopened tail\n')
        (self.root / 'searched').mkdir()
        searched = 'searched/partial.txt'
        (self.root / searched).write_text('first detail\nsecond detail\nrecord key\n')
        # Native read retains a short preview of an oversized line.
        (self.root / 'oversized.txt').write_text('x' * 100000 + '\n')

        def read(name, offset=1, limit=2):
            return ('read', {'file_path': name, 'offset': offset, 'limit': limit})

        def bash(command):
            return ('bash', {'command': command, 'description': 'Read the selected record window'})

        sequence = [
            ('load', ('load_tools', {'groups': ['coding']})),
            ('north-read', ('read', {'file_path': 'north.txt', 'limit': 2})),
            ('north-head', bash('head -n 2 north.txt')),
            ('north-cat', bash('cat north.txt | head -2')),
            ('north-range', read('north.txt', offset=2)),
            ('north-limit', read('north.txt', limit=1)),
            ('south-read', read('south.txt')),
            ('glob', ('glob', {'pattern': '*.txt', 'path': 'listed'})),
            ('grep', ('grep', {'pattern': 'record key', 'path': 'searched'})),
            ('listed-seen', read('listed/listed-seen.txt')),
            ('searched-partial', read(searched)),
            ('south-cat', bash('cat south.txt | head -2')),
            ('north-new-leads', bash('cd ' + str(self.root) + ' && head -2 north.txt')),
            ('north-no-new-leads', read('north.txt')),
            ('listed-unseen', read('listed/listed-unseen.txt')),
            ('searched-hit', read(searched, offset=3, limit=1)),
            ('east-head', bash('head -5 east.txt')),
            ('east-cat', bash('cat east.txt | head -n 5')),
            ('missing-first', read('missing.txt')),
            ('missing-second', read('missing.txt')),
            ('oversized-first', read('oversized.txt')),
            ('oversized-second', read('oversized.txt')),
        ]
        # A separate turn must start with fresh advisory state even when native
        # session history contains the original result and cooldown.
        fresh_turn = [[read('north.txt')], [read('north.txt')]]
        self.fixture.responses = [[call] for _, call in sequence] + [None, *fresh_turn]
        prompt = 'Check the supplied records and reply DISCOVERY_DONE.'
        followup = 'Check the selected record again.'
        if web:
            run_web(self.fixture, False, prompt=prompt, followup=followup)
        else:
            session = self.fixture.run_turn(prompt=prompt, legacy_default=False)
            self.fixture.run_turn(session, prompt=followup, legacy_default=False)
        self.assertEqual(len(self.fixture.requests), len(sequence) + len(fresh_turn) + 2)

        def tool_results(request):
            return [message['content'] for message in request['messages'] if message['role'] == 'tool']

        first = dict(zip((name for name, _ in sequence),
                         tool_results(self.fixture.requests[len(sequence)]), strict=True))
        for name, source, end in [('north-head', 'north.txt', 2), ('south-cat', 'south.txt', 2),
                                  ('north-new-leads', 'north.txt', 2), ('east-cat', 'east.txt', 3)]:
            self.assertIn(RETRIEVAL_MARKER + ' ' + SAME_CONTENT, first[name])
            self.assertIn('shared record\nshared record', first[name])
            self.assertIn(source + f'", lines 1–{end}', first[name])
        for name in ('north-read', 'north-cat', 'north-range', 'north-limit', 'south-read', 'north-no-new-leads', 'east-head',
                     'missing-first', 'missing-second', 'oversized-first', 'oversized-second'):
            self.assertNotIn(RETRIEVAL_MARKER, first[name], name)
        for name in ('missing-first', 'missing-second'):
            self.assertIn('missing.txt', first[name])
        for name in ('oversized-first', 'oversized-second'):
            self.assertIn('line truncated to', first[name])
        for name in ('north-head', 'east-cat'):
            self.assertNotIn(UNREAD_LOCATIONS, first[name])

        self.assertIn('listed-unseen.txt', first['glob'])
        self.assertNotIn('unopened tail', first['listed-seen'])
        self.assertIn('partial.txt', first['grep'])
        self.assertIn('Line 3: record key', first['grep'])
        self.assertNotIn('record key', first['searched-partial'])
        self.assertIn('3: record key', first['searched-hit'])
        for name in ('south-cat', 'north-new-leads'):
            _, locations = first[name].split(UNREAD_LOCATIONS, 1)
            self.assertIn('listed-unseen.txt', locations)
            self.assertIn('partial.txt", line 3', locations)
            self.assertNotIn('listed-seen.txt', locations)

        first_read, second_read = tool_results(self.fixture.requests[-1])[-2:]
        self.assertNotIn(RETRIEVAL_MARKER, first_read)
        self.assertIn(RETRIEVAL_MARKER + ' ' + SAME_CONTENT, second_read)
        self.assertNotIn(UNREAD_LOCATIONS, second_read)

    def test_headless_distinguishes_unchanged_local_content_and_unread_sources(self):
        self.exercise_unchanged_evidence(web=False)

    @unittest.skipUnless(os.environ.get('QODE_TEST_BROWSER') == '1', 'requires isolated native web browser')
    def test_standard_web_distinguishes_unchanged_local_content_and_unread_sources(self):
        self.exercise_unchanged_evidence(web=True)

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
