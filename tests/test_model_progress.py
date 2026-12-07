"""Progress uses backend evidence and remains readable without a full-screen UI."""

import io
import unittest
from unittest.mock import patch

from local_harness.model_progress import ModelProgressPrinter, operation_label, progress_bar


class ModelProgressTests(unittest.TestCase):
    def test_percentage_requires_valid_loading_evidence(self):
        self.assertIn('42%', progress_bar({'phase': 'loading', 'progress': .42}))
        self.assertIn('100%', progress_bar({'phase': 'loading', 'progress': 1}))
        for value in (None, True, '0.5', float('nan'), float('inf'), -1, 1.2):
            with self.subTest(value=value):
                self.assertNotIn('%', progress_bar({'phase': 'loading', 'progress': value}))
        for phase in ('unloading', 'verifying', 'cancelling', 'failed', 'unknown', 'cancelled'):
            with self.subTest(phase=phase):
                self.assertNotIn('%', progress_bar({'phase': phase, 'progress': 1}))

    def test_indeterminate_animation_and_cancellation_never_claim_completion(self):
        job = {'phase': 'unloading'}
        self.assertNotEqual(progress_bar(job, elapsed=0), progress_bar(job, elapsed=.25))
        job = {'phase': 'loading', 'progress': 1, 'cancel_requested': True}
        self.assertIn('Cancelling', operation_label(job))
        self.assertNotIn('100%', progress_bar(job))
        self.assertIn('unverified', operation_label({'phase': 'unknown'}))

    def test_redirected_output_is_sparse_plain_text_and_keeps_final_result(self):
        output = io.StringIO()
        display = ModelProgressPrinter(output)
        for amount in (.11, .12, .15, .21):
            display.update({'phase': 'loading', 'progress': amount})
        display.update({'phase': 'verifying', 'progress': 1})
        display.update({'phase': 'failed', 'progress': 1})
        display.close()
        text = output.getvalue()
        self.assertEqual(len(text.splitlines()), 4)
        self.assertIn('11%', text)
        self.assertIn('21%', text)
        self.assertIn('Verifying', text)
        self.assertIn('failed', text)
        self.assertNotIn('100%', text)
        self.assertNotIn('\r', text)
        self.assertNotIn('\x1b', text)

    def test_tty_line_updates_in_place_and_finishes_on_its_own_line(self):
        class Output(io.StringIO):
            def isatty(self): return True
        output = Output()
        with patch.dict('os.environ', {'TERM': 'xterm', 'NO_COLOR': '1'}):
            display = ModelProgressPrinter(output)
            display.update({'phase': 'unloading', 'elapsed_seconds': 1})
            display.update({'phase': 'loading', 'progress': .5, 'elapsed_seconds': 2})
            display.close()
        self.assertEqual(output.getvalue().count('\r'), 2)
        self.assertTrue(output.getvalue().endswith('\n'))
        self.assertNotIn('\x1b', output.getvalue())
