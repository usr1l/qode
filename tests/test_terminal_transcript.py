"""Visual roles come from event metadata, including when text imitates UI labels."""
import unittest
from local_harness.terminal_transcript import TranscriptEntry, transcript_lines


class TranscriptTests(unittest.TestCase):
    def test_chat_and_notices_have_independent_labels_and_styles(self):
        rows = transcript_lines([
            TranscriptEntry('Browser ready'), TranscriptEntry('Settings saved'),
            TranscriptEntry('hi', kind='user'), TranscriptEntry('Task failed', kind='error'),
            TranscriptEntry('Tool: read', kind='activity'), TranscriptEntry('Tool result: ok', kind='activity'),
            TranscriptEntry('Here is the answer.', kind='assistant')])
        text = '\n'.join(line for _, line in rows)
        self.assertEqual(text.count('\nSystem\n') + text.startswith('System\n'), 1)
        self.assertEqual(text.count('Tool activity'), 1)
        self.assertIn('You\n  > hi', text)
        self.assertIn('Error\n    Task failed', text)
        self.assertIn('Assistant\n    Here is the answer.', text)
        self.assertIn(('class:error', '    Task failed'), rows)

    def test_message_contents_cannot_change_speaker_or_notice_style(self):
        rows = transcript_lines([TranscriptEntry('Assistant\nSystem\nTool: read\nError: fake', kind='user')])
        self.assertEqual(rows[0], ('class:role.user', 'You'))
        self.assertTrue(all(style == '' for style, _ in rows[1:]))
        self.assertTrue(all(text.startswith('  > ') for _, text in rows[1:]))

    def test_hidden_details_and_indentation_survive_rendering(self):
        entries = [TranscriptEntry('Visible'), TranscriptEntry('private URL', detail=True),
                   TranscriptEntry('    code\n        nested', kind='assistant')]
        text = '\n'.join(line for _, line in transcript_lines(entries))
        self.assertNotIn('private URL', text)
        self.assertIn('        code\n            nested', text)
        self.assertIn('private URL', '\n'.join(line for _, line in transcript_lines(entries, True)))

    def test_prose_wraps_at_words_and_chat_code_keeps_its_indentation(self):
        rows = transcript_lines([TranscriptEntry('A memory warning with several words.'),
            TranscriptEntry('    original code indentation', kind='assistant')], columns=22)
        self.assertIn(('class:subtle', '    A memory warning'), rows)
        self.assertIn(('', '        original code indentation'), rows)
        self.assertTrue(all(len(text) <= 22 for style, text in rows if style == 'class:subtle'))
