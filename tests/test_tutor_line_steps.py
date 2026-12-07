"""Check installed tutor routing and that explicit short actions stay local to the turn."""
from pathlib import Path
import json
import shutil
import sys
import subprocess
import unittest
from unittest.mock import patch

import cli
from local_harness.config import RuntimeConfig
from local_harness.executables import linux_node
from local_harness.tutor_instructions import hint_thread_settings, requested_line_step


class LineStepTests(unittest.TestCase):
    def test_one_shot_image_and_interactive_modes(self):
        for key in ('next-line', 'next-line-hint'):
            with self.subTest(key=key), patch.object(cli.RuntimeConfig, 'from_env', return_value=RuntimeConfig()), patch(
                    'local_harness.screenshot_ocr.recognize', return_value=('fixture', 'if needed in seen:')), patch(
                    'local_harness.deepseek_launch.launch', return_value=0) as native, patch(
                    'local_harness.terminal_chat.run_terminal', return_value=0) as terminal:
                self.assertEqual(cli.main(['tutor','--'+key,'--image','code.png']),0)
                options = native.call_args.kwargs
                self.assertIn('if needed in seen:', options['prompt'])
                self.assertIs(options['thread_settings'], hint_thread_settings)
                self.assertEqual(cli.main(['tutor','--'+key,'--plain','--no-web']),0)
                self.assertEqual(terminal.call_args.kwargs['tutor_mode'],key)

    def test_natural_actions_do_not_match_code_examples(self):
        self.assertEqual(requested_line_step('Next line hint?'), 'next-line-hint')
        self.assertEqual(requested_line_step('Show me the next line.'), 'next-line')
        self.assertIsNone(requested_line_step('How do I read the next line in Go?'))
        self.assertIsNone(requested_line_step('print("next line")'))

    def test_static_cursor_branch_facts(self):
        helper = Path(__file__).resolve().parents[1] / 'scripts/deepseek_runtime/programming-tutor/cursor_facts.py'
        cases = [
            ('def f(x, pool):\n    if x not in pool:\n        add(x)\n    else:\n        if not ready or invalid(x):\n            return',
             ['x was in pool', 'ready evaluated as true', 'invalid(x) evaluated as false']),
            ('scale = {"cm": 10, "mm": 1}\nif unit in scale:',
             ['unit was in scale', "For example, if unit is 'cm' and scale has the displayed literal entries, scale[unit] is 10."]),
            ('scale = unsafe()\nif unit in scale:', ['unit was in scale']),
            ('def f(values):\n    cache = set()\n    for token in values:\n        if token in cache:\n            return True',
             ['token was outside cache', 'Try two identical items in succession. cache starts as set(). Its only other use in the prefix tests membership. If the first iteration simply advances, the second membership test gives the same result. Focus the hint on the missing change to cache that lets the next iteration recognize the earlier token.']),
            ('def f(values, blocked):\n    for token in values:\n        if token in blocked:\n            return True', ['token was outside blocked']),
            ('if available and ready:', ['available evaluated as true', 'ready evaluated as true']),
            ('if a or b:', ['a or b evaluated as true']),
            ('def f(thing):\n    if thing:\n        local = 1\n        return local', []),
            ('if stale:\n    def later():\n        if active:', ['active evaluated as true']),
            ('def broken(\n', []),
            ('raise RuntimeError("learner input was executed")', []),
        ]
        for source, expected in cases:
            with self.subTest(source=source):
                result = subprocess.run([sys.executable, '-I', '-S', str(helper)], input=source,
                                        capture_output=True, check=True, text=True)
                self.assertEqual(json.loads(result.stdout), expected)

    @unittest.skipUnless(shutil.which('node'), 'requires Node')
    def test_native_delivery_filter(self):
        subprocess.run([linux_node(), str(Path(__file__).with_suffix('.mjs'))], check=True)
