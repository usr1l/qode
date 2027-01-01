"""Tutor screenshot dispatch uses only user-selected local files."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
import struct

import cli
from local_harness.config import RuntimeConfig
from local_harness.screenshot_ocr import read_screenshot, tutor_prompt


class ScreenshotTests(TestCase):
    def test_bad_input_does_not_reach_model(self):
        with TemporaryDirectory() as folder:
            image = Path(folder) / 'large.png'
            image.write_bytes(b'\x89PNG\r\n\x1a\n' + b'\0'*8 + struct.pack('>II',20000,20000))
            with self.assertRaisesRegex(ValueError,'dimensions'):
                read_screenshot(image)
            image.write_bytes(b'not an image')
            with patch.object(cli.RuntimeConfig,'from_env',return_value=RuntimeConfig()), patch(
                    'local_harness.deepseek_launch.launch') as launch:
                self.assertEqual(cli.main(['tutor','--image',str(image)]),1)
                launch.assert_not_called()

    def test_tutor_calls_normal_chat_with_ordered_transcriptions(self):
        with patch.object(cli.RuntimeConfig,'from_env',return_value=RuntimeConfig()), patch(
                'local_harness.screenshot_ocr.recognize',side_effect=[
                    ('local','def first():'),('local','print(second)')]), patch(
                'local_harness.deepseek_launch.launch',return_value=0) as launch:
            self.assertEqual(cli.main(['tutor','--image','a.png','--image','b.png','Explain the loop']),0)
        kwargs=launch.call_args.kwargs
        self.assertFalse(kwargs['web'])
        prompt=kwargs['prompt']
        self.assertIn('Explain the loop',prompt)
        self.assertLess(prompt.index('first()'),prompt.index('print(second)'))
        self.assertIn('OCR can misread',prompt)
        with self.assertRaisesRegex(ValueError, 'question or an exercise screenshot'):
            tutor_prompt(None, [])
