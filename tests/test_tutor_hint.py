"""Hint requests share ordinary native model, tool, and per-chat controls."""
import os
import unittest
from unittest.mock import patch

import cli
from local_harness.config import RuntimeConfig
from local_harness.tutor_instructions import (answer_only_prompt, answer_thread_settings, concise_hint_prompt, concise_solution_prompt,
                                             hint_thread_settings, solve_thread_settings, teaching_prompt)


class TutorHintTests(unittest.TestCase):
    def test_cli_routes_only_explicit_hint_through_short_policy(self):
        for arguments, hint in [
            (['--hint', 'Help with this loop'], True),
            (['--image', 'exercise.png'], False),
            (['--hint', '--image', 'exercise.png', 'Where is my boundary wrong?'], True),
            (['Explain with a complete working example'], False),
        ]:
            with self.subTest(arguments=arguments), patch.object(cli.RuntimeConfig, 'from_env', return_value=RuntimeConfig()), patch(
                    'local_harness.screenshot_ocr.recognize', return_value=('fixture', 'array[0]')), patch(
                    'local_harness.deepseek_launch.launch', return_value=0) as launch:
                self.assertEqual(cli.main(['tutor', *arguments]), 0)
                settings = launch.call_args.kwargs['thread_settings']
                self.assertIs(settings, hint_thread_settings if hint else None)
                prompt = launch.call_args.kwargs['prompt']
                self.assertEqual(prompt.startswith(concise_hint_prompt('')), hint)
                if '--image' in arguments:
                    self.assertIn('array[0]', prompt)

    def test_answer_and_default_match_shared_prompts_and_screenshot_mode(self):
        with patch.object(cli.RuntimeConfig, 'from_env', return_value=RuntimeConfig()), patch(
                'local_harness.screenshot_ocr.recognize', return_value=('fixture', '[3,7,10]')), patch(
                'local_harness.deepseek_launch.launch', return_value=0) as launch:
            for flags, build in [([], teaching_prompt), (['--answer'], answer_only_prompt)]:
                self.assertEqual(cli.main(['tutor', *flags, '--image', 'exercise.png']), 0)
                prompt = launch.call_args.kwargs['prompt']
                if flags:
                    self.assertTrue(prompt.endswith(answer_only_prompt('')))
                    self.assertIs(launch.call_args.kwargs['thread_settings'], answer_thread_settings)
                else:
                    self.assertTrue(prompt.startswith(build('Read the exercise in the attached screenshot.')))
                    self.assertIsNone(launch.call_args.kwargs['thread_settings'])
                self.assertIn('[3,7,10]', prompt)
            self.assertEqual(cli.main(['tutor', 'Please give me one hint']), 0)
            self.assertEqual(launch.call_args.kwargs['prompt'], teaching_prompt('Please give me one hint'))
        with patch.object(cli.RuntimeConfig, 'from_env', return_value=RuntimeConfig()), patch(
                'local_harness.terminal_chat.run_terminal', return_value=0) as terminal:
            self.assertEqual(cli.main(['tutor', '--no-web']), 0)
            self.assertFalse(terminal.call_args.kwargs['start_browser'])

    def test_solve_admits_screenshot_only_and_rejects_ambiguous_modes(self):
        with patch.object(cli.RuntimeConfig, 'from_env', return_value=RuntimeConfig()), patch(
                'local_harness.screenshot_ocr.recognize', return_value=('fixture', 'Input: [1,2]')), patch(
                'local_harness.deepseek_launch.launch', return_value=0) as launch:
            self.assertEqual(cli.main(['tutor', '--solve', '--image', 'exercise.png']), 0)
            self.assertIs(launch.call_args.kwargs['thread_settings'], solve_thread_settings)
            self.assertIn(concise_solution_prompt('Solve the exercise in the attached screenshot.'), launch.call_args.kwargs['prompt'])
            self.assertIn('Input: [1,2]', launch.call_args.kwargs['prompt'])
            launch.reset_mock()
            self.assertEqual(cli.main(['tutor', '--solve']), 1)
            for switches in [('--hint', '--solve'), ('--hint', '--answer'), ('--answer', '--solve')]:
                with self.assertRaises(SystemExit):
                    cli.main(['tutor', *switches, 'Two Sum'])
            launch.assert_not_called()

    def test_caps_respect_model_capability_and_smaller_existing_limit(self):
        defaults = {'context_tokens': 4096, 'max_output_tokens': 100, 'temperature': .35,
                    'reasoning_effort': 'on', 'reasoning_budget_tokens': 75}
        off = hint_thread_settings(defaults, {'options': [{'value': 'off'}]})
        self.assertEqual((off['max_output_tokens'], off['temperature'], off['reasoning_effort']), (100, .35, 'off'))
        self.assertNotIn('reasoning_budget_tokens', off)
        self.assertEqual(solve_thread_settings(defaults, {})['max_output_tokens'], 100)
        fixed = hint_thread_settings({**defaults, 'max_output_tokens': 1000, 'reasoning_budget_tokens': 500}, {})
        self.assertEqual((fixed['max_output_tokens'], fixed['reasoning_budget_tokens'], fixed['reasoning_effort']), (192, 191, 'on'))
        self.assertEqual(defaults['reasoning_budget_tokens'], 75)
        for allowance in (64, 4096):
            original = {'context_tokens':8192, 'max_output_tokens':allowance, 'temperature':.45}
            self.assertEqual(answer_thread_settings(original, {}), original)
            self.assertEqual(answer_thread_settings(original, {'options':[{'value':'off'}]}),
                             {**original, 'reasoning_effort':'off'})


@unittest.skipUnless(os.environ.get('QODE_TEST_DEEPSEEK') == '1', 'requires installed native runtime')
class NativeTutorHintTests(unittest.TestCase):
    def setUp(self):
        from test_thread_runtime import NativeThreadSettingsTests
        NativeThreadSettingsTests.setUp(self)

    def test_cli_wire_honors_hint_cap_and_preserves_normal_solution_profile(self):
        config_path = self.directory / 'config.json'
        original = config_path.read_bytes()
        with patch('local_harness.model_relay.ModelManager', return_value=self.manager), patch.dict(
                os.environ, {'LOCAL_LLM_MAX_OUTPUT_TOKENS': '1024'}):
            for arguments, expected in [(['--hint', 'What observation helps?'], 192),
                                        (['--solve', 'Implement Two Sum.'], 768),
                                        (['--answer', 'What is O(1)?'], 1024),
                                        (['Give me a complete worked solution.'], 1024)]:
                self.assertEqual(cli.main(['--config', str(config_path), 'tutor', *arguments]), 0)
                wire = self.requests[-1]
                self.assertEqual(wire['max_tokens'], expected)
                self.assertEqual(wire['temperature'], .2)
                builders = {'--answer': answer_only_prompt, '--hint': concise_hint_prompt, '--solve': concise_solution_prompt}
                if arguments[0] in builders:
                    self.assertEqual(wire['reasoning_effort'], 'none')
                else:
                    self.assertNotIn('reasoning_effort', wire)
                phrase = builders.get(arguments[0], teaching_prompt)
                self.assertTrue(any(phrase(arguments[-1]) in message['content'] for message in wire['messages']
                                    if message['role'] == 'user'))
            self.manager.backend.models[0]['capabilities'] = {}
            self.assertEqual(cli.main(['--config', str(config_path), 'tutor', '--hint', 'What fact helps?']), 0)
            self.assertNotIn('reasoning_effort', self.requests[-1])
            self.assertEqual(self.requests[-1]['max_tokens'], 192)
        self.assertEqual(len(self.requests), 5)
        self.assertEqual(config_path.read_bytes(), original)
