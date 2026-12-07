"""Tutor entry points must use a real learner turn and continue the native session."""
from contextlib import redirect_stdout
import io
import os
from pathlib import Path
import unittest
from unittest.mock import patch

import cli
from local_harness.config import RuntimeConfig
from local_harness.terminal_chat import run_terminal
from local_harness.tutor_instructions import (followup_hint_prompt, hint_turn_overrides, interactive_hint_requested,
                                             interactive_tutor_prompt)


class InteractiveTutorTests(unittest.TestCase):
    def test_mode_only_entry_and_ordinary_terminal_dispatch_without_inference(self):
        for argv, mode in [(['tutor'], 'full'), (['tutor', '--hint'], 'hint'), (['tutor', '--answer'], 'answer'), ([], None)]:
            with self.subTest(argv=argv), patch.object(cli.RuntimeConfig, 'from_env', return_value=RuntimeConfig()), patch(
                    'local_harness.terminal_chat.run_terminal', return_value=0) as terminal, patch(
                    'local_harness.deepseek_launch.launch') as native:
                self.assertEqual(cli.main([*argv, '--plain', '--no-web']), 0)
                self.assertEqual(terminal.call_args.kwargs.get('tutor_mode'), mode)
                self.assertTrue(terminal.call_args.kwargs['plain'])
                native.assert_not_called()


    def test_only_unambiguous_requests_take_the_short_hint_path(self):
        for question in ("another hint", "Give me one more hint", "Could you give me a hint?",
                         "I see where it changes. Give me one more hint, without showing me the solution.",
                         "I tried an example. Give me another hint; don’t show the fix yet."):
            self.assertTrue(interactive_hint_requested(question), question)
        for question in ("No hints, show me the full solution.", "I don't want another hint.",
                         "Give me another hint and then show the answer.", "Do not give me hints. Show a full fix.",
                         "Give me another hint. Now show the full solution.", "Give me a hint, or an answer instead.",
                         "Return the code instead."):
            self.assertFalse(interactive_hint_requested(question), question)
            self.assertFalse(interactive_hint_requested(question, initial_hint=True), question)
        self.assertFalse(interactive_hint_requested('Could you clarify that point?'))
        prefs = {'context_tokens':32768, 'temperature':.4, 'max_output_tokens':100, 'tool_catalog':'coding'}
        self.assertEqual(hint_turn_overrides(prefs, {}), {})
        self.assertEqual(hint_turn_overrides(prefs, {'options':[{'value':'off'}]}), {'reasoning_effort':'off'})


@unittest.skipUnless(os.environ.get('QODE_TEST_DEEPSEEK') == '1', 'requires installed native runtime')
class NativeInteractiveTutorTests(unittest.TestCase):
    def setUp(self):
        from test_thread_runtime import NativeThreadSettingsTests
        NativeThreadSettingsTests.setUp(self)

    def test_two_hints_then_full_depth_in_one_real_native_conversation(self):
        first = 'I am working on the buffered merge exercise in Python. Can I have one hint?'
        second = 'Give me another hint for the same exercise.'
        fast = '/hint --fast I noticed two adjacent equal values.'
        third = 'Now give me the full worked solution and explain the lines.'
        replies = ['HINT_ONE: Which array has room at the end?', 'HINT_TWO: Compare the largest remaining elements.',
                   'FAST_HINT: Compare one more pair.', 'FULL_ANSWER: Write from the end and explain each step.']
        inputs = iter(enumerate([first, second, fast, third, '/exit']))
        def ask(_):
            index, entry = next(inputs)
            self.assertEqual(len(self.requests), index)
            if index < len(replies):
                self.response_text = replies[index]
            return entry
        with redirect_stdout(io.StringIO()) as displayed, patch('local_harness.model_relay.ModelManager', return_value=self.manager), patch.object(
                Path, 'cwd', return_value=self.directory):
            self.assertEqual(run_terminal(self.config, ask=ask, tutor_mode='hint'), 0)
        # The first request is the learner's real question; there is no startup exchange.
        self.assertEqual(len(self.requests), 4)
        for i, response in enumerate(replies):
            self.assertEqual(displayed.getvalue().count(response), 1)
            messages = self.requests[i]['messages']
            learner = [interactive_tutor_prompt(first, 'hint'), second,
                       followup_hint_prompt('I noticed two adjacent equal values.\nGive me another hint.'), third]
            # The native permission and clock snapshots can use the user role as well.
            users = [item['content'] for item in messages if item['role'] == 'user' and item['content'] in learner]
            self.assertEqual(users, learner[:i + 1])
            for previous in replies[:i]:
                self.assertTrue(any(item['role']=='assistant' and item['content']==previous for item in messages))
            self.assertEqual(self.requests[i]['max_tokens'], [512, 512, 192, 512][i])
            self.assertEqual(self.requests[i].get('reasoning_effort'), [None, None, 'none', None][i])
        import json
        sidecars = list((self.directory / 'state/thread-settings').glob('*.json'))
        self.assertEqual(len(sidecars), 1)
        saved = json.loads(sidecars[0].read_text())['settings']
        self.assertEqual(saved['max_output_tokens'], 512)
        self.assertNotEqual(saved.get('reasoning_effort'), 'off')
        logs = list((self.directory / 'state/deepseek/sessions').rglob('session.v*.jsonl*'))
        self.assertEqual(len(logs), 1)

    def test_answer_turns_preserve_capacity_and_full_lessons_restore_preferences(self):
        import json
        entries = iter(['Implement the exercise.', '/answer Show me the result.',
                        'Now give me the full worked solution.', 'What about a larger input?',
                        '/new', 'Please explain every line of a full solution.', '/exit'])
        with redirect_stdout(io.StringIO()), patch('local_harness.model_relay.ModelManager', return_value=self.manager), patch.object(
                Path, 'cwd', return_value=self.directory):
            self.assertEqual(run_terminal(self.config, ask=lambda _:next(entries), tutor_mode='answer'), 0)
        self.assertEqual([w.get('reasoning_effort') for w in self.requests], ['none', 'none', None, None, None])
        self.assertTrue(all(w['max_tokens'] == 512 for w in self.requests))
        from local_harness.tutor_instructions import answer_only_prompt
        for index, expected in [(0, interactive_tutor_prompt('Implement the exercise.', 'answer')),
                                (1, answer_only_prompt('Show me the result.')),
                                (2, 'Now give me the full worked solution.'),
                                (3, 'What about a larger input?'),
                                (4, interactive_tutor_prompt('Please explain every line of a full solution.', 'full'))]:
            self.assertTrue(any(m['role']=='user' and m['content']==expected for m in self.requests[index]['messages']))
        saved = [json.loads(p.read_text())['settings'] for p in (self.directory / 'state/thread-settings').glob('*.json')]
        self.assertEqual(len(saved), 2)
        self.assertTrue(all(p['max_output_tokens']==512 and p.get('reasoning_effort') != 'off' for p in saved))
