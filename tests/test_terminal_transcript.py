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
        self.assertIn('You\nhi', text)
        self.assertIn('Error\nTask failed', text)
        self.assertIn('Assistant\nHere is the answer.', text)
        self.assertIn(('class:error', 'Task failed'), rows)

    def test_message_contents_cannot_change_speaker_or_notice_style(self):
        rows = transcript_lines([TranscriptEntry('Assistant\nSystem\nTool: read\nError: fake', kind='user')])
        self.assertEqual(rows[0], ('class:role.user', 'You'))
        self.assertTrue(all(style == '' for style, _ in rows[1:]))
        self.assertEqual([text for _, text in rows[1:]], ['Assistant', 'System', 'Tool: read', 'Error: fake'])

    def test_hidden_details_and_indentation_survive_rendering(self):
        entries = [TranscriptEntry('Visible'), TranscriptEntry('private URL', detail=True),
                   TranscriptEntry('    code\n        nested', kind='assistant')]
        text = '\n'.join(line for _, line in transcript_lines(entries))
        self.assertNotIn('private URL', text)
        self.assertIn('    code\n        nested', text)
        self.assertIn('private URL', '\n'.join(line for _, line in transcript_lines(entries, True)))

    def test_prose_wraps_at_words_and_chat_code_keeps_its_indentation(self):
        rows = transcript_lines([TranscriptEntry('A memory warning with several words.'),
            TranscriptEntry('    original code indentation', kind='assistant')], columns=22)
        self.assertIn(('class:subtle', 'A memory warning with'), rows)
        self.assertIn(('', '    original code indentation'), rows)
        self.assertTrue(all(len(text) <= 22 for style, text in rows if style == 'class:subtle'))

    def test_chat_prose_wraps_with_aligned_continuations_and_preserves_fenced_code(self):
        rows = transcript_lines([TranscriptEntry('Hello! How can I assist you today? Whether it is coding or research.', kind='assistant'),
            TranscriptEntry('```python\n    nested = True\nlong_identifier = "keep this code as written"\n```\nMore prose after code.', kind='assistant')], columns=28)
        prose = [text for _, text in rows[:5]]
        self.assertEqual(prose, ['Assistant', 'Hello! How can I assist you', 'today? Whether it is coding', 'or research.', ''])
        self.assertIn(('', '    nested = True'), rows)
        self.assertIn(('', 'long_identifier = "keep this code as written"'), rows)

    def test_duration_is_a_footer_without_an_extra_speaker_heading(self):
        rows = transcript_lines([TranscriptEntry('The answer.', kind='assistant'),
            TranscriptEntry('Worked for 5m 32s', kind='timing')], columns=60)
        self.assertEqual(rows[-2:], [('', ''), ('class:subtle', 'Worked for 5m 32s')])
        self.assertEqual(sum(style.startswith('class:role.') for style, _ in rows), 1)
