"""Layout interaction with real key decoding, resize handling and private fixtures."""

import os
from pathlib import Path
import queue
import tempfile
import threading
import time
import unittest
from unittest.mock import Mock, patch

from local_harness.config import RuntimeConfig
from local_harness.model_selection import save_active_selection
from local_harness.terminal_dependencies import enable_terminal_dependencies
from local_harness.terminal_screen import startup_details, screen_available

AVAILABLE = enable_terminal_dependencies()


class TerminalMetadataTests(unittest.TestCase):
    def test_cached_weight_label_requires_matching_selected_instance(self):
        with tempfile.TemporaryDirectory() as directory:
            config = RuntimeConfig(state_dir=directory)
            save_active_selection(config, 'qode-load-fixture', 'publisher/Qwen-9B-Q6_K.gguf')
            with patch.dict(os.environ, {}, clear=True):
                values = startup_details(config)
                self.assertEqual(values['model'], 'Qwen 9B (Q6_K)')
                self.assertEqual(values['instance'], 'qode-load-fixture')
            with patch.dict(os.environ, {'LOCAL_LLM_MODEL': 'explicit'}):
                self.assertEqual(startup_details(config)['model'], config.model)

    def test_missing_dependencies_and_dumb_terminals_have_plain_fallback(self):
        with patch('sys.stdin.isatty', return_value=True), patch('sys.stdout.isatty', return_value=True):
            with patch.dict(os.environ, {'TERM': 'dumb'}):
                self.assertFalse(screen_available())
            with patch.dict(os.environ, {'TERM': 'xterm'}), patch('local_harness.terminal_screen.enable_terminal_dependencies', return_value=False):
                self.assertFalse(screen_available())


@unittest.skipUnless(AVAILABLE, 'install pinned terminal dependencies with setup.sh')
class TerminalScreenTests(unittest.TestCase):
    def setUp(self):
        from prompt_toolkit.data_structures import Size
        from prompt_toolkit.input import create_pipe_input
        from prompt_toolkit.output import DummyOutput
        from local_harness.terminal_screen import TerminalScreen
        class Output(DummyOutput):
            size = Size(rows=28, columns=100)
            def get_size(self): return self.size
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.input_context = create_pipe_input()
        self.pipe = self.input_context.__enter__()
        self.addCleanup(self.input_context.__exit__, None, None, None)
        self.output = Output()
        self.screen = TerminalScreen(RuntimeConfig(state_dir=self.directory.name), input=self.pipe, output=self.output)
        self.screen.start()
        self.addCleanup(self.screen.close)

    def until(self, condition):
        end = time.monotonic() + 5
        while time.monotonic() < end:
            if condition(): return
            time.sleep(.01)
        self.fail('Terminal condition did not become true')

    def ask(self):
        result = queue.Queue()
        def read():
            try: result.put(self.screen.ask(''))
            except BaseException as exc: result.put(exc)
        thread = threading.Thread(target=read, daemon=True)
        thread.start()
        self.until(lambda: self.screen.awaiting_input)
        return result

    def wheel(self, area, *, down=False):
        self.until(lambda: area.window.render_info is not None)
        info = area.window.render_info
        self.pipe.send_text(f'\x1b[<{65 if down else 64};{info._x_offset + 2};{info._y_offset + 1}M')

    def test_mouse_wheel_scrolls_conversation_without_changing_prompt_history(self):
        first = self.ask()
        self.pipe.send_text('previous prompt\r')
        self.assertEqual(first.get(timeout=5), 'previous prompt')
        self.screen.message('assistant', '\n'.join(f'Conversation line {i}' for i in range(100)))
        result = self.ask()
        self.until(lambda: self.screen.transcript.window.vertical_scroll > 50)
        initial_scroll = self.screen.transcript.window.vertical_scroll
        self.assertTrue(self.screen.app.mouse_support())
        self.wheel(self.screen.transcript)
        self.until(lambda: self.screen.transcript.window.vertical_scroll < initial_scroll)
        self.assertFalse(self.screen.follow)
        self.assertEqual(self.screen.composer.text, '')
        self.assertIs(self.screen.app.layout.current_control, self.screen.composer.control)
        self.wheel(self.screen.composer)
        self.pipe.send_text('draft')
        self.until(lambda: self.screen.composer.text.endswith('draft'))
        self.assertEqual(self.screen.composer.text, 'draft')
        position = self.screen.transcript.window.vertical_scroll
        self.screen.message('assistant', 'A new message while reading older output')
        self.until(lambda: 'A new message while' in self.screen.transcript.text)
        self.assertEqual(self.screen.transcript.window.vertical_scroll, position)
        self.assertEqual(self.screen.composer.text, 'draft')
        self.pipe.send_text('\x03')
        self.until(lambda: self.screen.composer.text == '' and len(self.screen.composer.buffer._working_lines) > 1)
        self.pipe.send_text('\x1b[A')
        self.until(lambda: self.screen.composer.text == 'previous prompt')
        self.pipe.send_text('\x1b[B')
        self.until(lambda: self.screen.composer.text == '')
        for _ in range(12): self.wheel(self.screen.transcript, down=True)
        self.until(lambda: self.screen.follow)
        self.assertIs(self.screen.app.layout.current_control, self.screen.composer.control)
        self.pipe.send_text('\x04'); self.assertIsInstance(result.get(timeout=5), EOFError)

    def test_wheel_without_coordinates_and_multiline_composer_keep_focus(self):
        result = self.ask()
        self.screen.message('assistant', '\n'.join(f'Line {i}' for i in range(100)))
        self.pipe.send_text('\x1b[200~first line\nsecond line\x1b[201~')
        self.until(lambda: self.screen.composer.text == 'first line\nsecond line')
        self.until(lambda: self.screen.transcript.window.vertical_scroll > 50)
        position = self.screen.transcript.window.vertical_scroll
        self.wheel(self.screen.composer)
        self.wheel(self.screen.composer, down=True)
        self.pipe.send_text('\x1b[62~!')
        self.until(lambda: self.screen.composer.text.endswith('!'))
        self.until(lambda: self.screen.transcript.window.vertical_scroll < position)
        self.assertEqual(self.screen.composer.text, 'first line\nsecond line!')
        self.assertIs(self.screen.app.layout.current_control, self.screen.composer.control)
        self.pipe.send_text('\x1b[63~')
        self.until(lambda: self.screen.follow)
        self.pipe.send_text('\r'); self.assertEqual(result.get(timeout=5), 'first line\nsecond line!')

    def test_wheel_cannot_change_picker_selection_or_field_value(self):
        chosen = queue.Queue()
        threading.Thread(target=lambda: chosen.put(self.screen.choose('Choose',
            [('one', 'One'), ('two', 'Two'), ('three', 'Three')], 'two')), daemon=True).start()
        self.until(lambda: self.screen.picker.active)
        self.pipe.send_text('\x1b[62~\x1b[B\r')
        self.assertEqual(chosen.get(timeout=5), 'three')
        edited = self.edit_value()
        self.pipe.send_text('2048')
        self.until(lambda: self.screen.field.editor.text == '2048')
        self.wheel(self.screen.field.editor)
        self.pipe.send_text('\x1b[62~\x1b[63~\r')
        self.assertEqual(edited.get(timeout=5), 2048)

    def test_live_response_reconciles_or_discards_without_touching_draft(self):
        self.screen.status('Waiting for model output')
        self.pipe.send_text('unsent draft')
        self.until(lambda: self.screen.composer.text == 'unsent draft')
        self.screen.start_stream()
        self.screen.stream_text('First 🙂\n    code')
        self.until(lambda: 'First 🙂' in self.screen.transcript.text)
        self.assertIn('Assistant (streaming)', self.screen.transcript.text)
        self.screen.finish_stream('First 🙂\n    code')
        self.until(lambda: 'Assistant (streaming)' not in self.screen.transcript.text)
        self.assertEqual(self.screen.transcript.text.count('First 🙂'), 1)
        self.screen.start_stream(); self.screen.stream_text('DISCARDED')
        self.until(lambda: 'DISCARDED' in self.screen.transcript.text)
        self.screen.finish_stream(committed=False)
        self.until(lambda: 'DISCARDED' not in self.screen.transcript.text)
        self.assertIn('First 🙂', self.screen.transcript.text)
        self.assertEqual(self.screen.composer.text, 'unsent draft')
        self.assertEqual(self.screen.characters, sum(len(entry.text) for entry in self.screen.entries))

    def test_live_progress_clears_on_idle_and_stream_stays_bounded(self):
        data = dict(phase='tools', label='Using read', step=2, requests=2, tools_completed=1,
                    tools_failed=0, active_tools=1, started_at=1000, last_activity_at=2000)
        self.screen.progress(data)
        self.until(lambda: self.screen.task_progress is not None)
        self.assertTrue(self.screen.progress_visible())
        self.assertIn('Tools 1', ''.join(text for _, text in self.screen.status_fragments()))
        with patch.object(self.screen, 'MAX_TRANSCRIPT', 1000):
            self.screen.start_stream(); self.screen.stream_text('x' * 2000); self.screen.stream_text('TAIL')
            self.until(lambda: self.screen.transcript.text.endswith('TAIL'))
            self.assertLessEqual(self.screen.characters, 1000)
            self.assertIn('Display truncated', self.screen.transcript.text)
        result = self.ask()
        self.assertIsNone(self.screen.task_progress)
        self.assertFalse(self.screen.progress_visible())
        self.pipe.send_text('\x04'); self.assertIsInstance(result.get(timeout=5), EOFError)

    def test_rendered_progress_is_one_row_and_duration_stays_with_the_turn(self):
        from prompt_toolkit.data_structures import Size
        self.screen.message('user', 'Search for today’s basketball games.')
        self.screen.activity('Searching the web: basketball games today')
        self.screen.status('Waiting for model output')
        self.screen.progress(dict(phase='waiting', label='Waiting for model output', step=2, requests=2,
            tools_completed=1, tools_failed=0, active_tools=0, started_at=1000,
            last_activity_at=int(time.time() * 1000)))
        self.pipe.send_text('draft stays here')
        self.until(lambda: self.screen.composer.text == 'draft stays here')
        for width in (100, 60, 48):
            previous = self.screen.app.render_counter
            self.output.size = Size(rows=30, columns=width)
            self.screen.app.invalidate()
            self.until(lambda: self.screen.app.render_counter > previous
                       and self.screen.app.renderer._last_screen is not None
                       and self.screen.transcript.window.render_info is not None
                       and self.screen.transcript.window.render_info.window_width == width - 9)
            rendered = self.screen.app.renderer._last_screen
            rows = [''.join(rendered.data_buffer[y][x].char for x in range(width)) for y in range(30)]
            self.assertEqual(sum('Step 2' in row for row in rows), 1, rows)
            status = next(row for row in rows if 'Step 2' in row)
            self.assertIn('Tools 1', status)
            self.assertTrue(any('Searching the web:' in row for row in rows))
            self.assertEqual(self.screen.composer.text, 'draft stays here')
        self.screen.turn_finished('completed', 332.5)
        self.until(lambda: 'Worked for 5m 32s' in self.screen.transcript.text)
        result = self.ask()
        self.assertIn('Worked for 5m 32s', self.screen.transcript.text)
        self.pipe.send_text('\r')
        self.assertEqual(result.get(timeout=5), 'draft stays here')

    def test_shared_model_updates_label_and_keeps_draft_and_session(self):
        self.screen.session('session-shared')
        self.screen.thread_settings({'context_tokens': 131072, 'max_output_tokens': 512, 'temperature': .3})
        result = self.ask()
        self.pipe.send_text('keep this draft')
        self.until(lambda: self.screen.composer.text == 'keep this draft')
        self.screen.shared_model({'status': 'loaded', 'model': {
            'id': 'new-instance', 'name': 'New model', 'contextWindow': 65536,
            'maxTokens': 2048, 'settings': {'temperature': .7}}})
        self.until(lambda: self.screen.details['instance'] == 'new-instance')
        self.assertEqual(self.screen.session_id, 'session-shared')
        self.assertEqual(self.screen.details['context'], 131072)
        self.assertEqual(self.screen.details['temperature'], .3)
        self.assertEqual(self.screen.details['max_output_tokens'], 512)
        self.assertIn('65,536 available', ''.join(text for _, text in self.screen.header_fragments()))
        self.assertEqual(self.screen.composer.text, 'keep this draft')
        self.screen.shared_model({'status': 'unloaded', 'model': None, 'message': 'No model loaded'})
        self.until(lambda: self.screen.details['model'] == 'No model loaded')
        self.assertEqual(self.screen.composer.text, 'keep this draft')
        self.pipe.send_text('\r')
        self.assertEqual(result.get(timeout=3), 'keep this draft')

    def test_bracketed_paste_multiline_submission_and_exit(self):
        result = self.ask()
        self.pipe.send_text('\x1b[200~  first\n    second\x1b[201~')
        self.until(lambda: self.screen.composer.text == '  first\n    second')
        self.assertTrue(result.empty())
        self.pipe.send_text('\r')
        self.assertEqual(result.get(timeout=5), '  first\n    second')
        self.assertIn('You', self.screen.transcript.text)
        result = self.ask()
        self.pipe.send_text('\x04')
        self.assertIsInstance(result.get(timeout=5), EOFError)

    def edit_value(self):
        result = queue.Queue()
        threading.Thread(target=lambda: result.put(self.screen.edit_value(
            'Context tokens', 32768, 'Enter a whole number from 1024 to 262144.', int)), daemon=True).start()
        self.until(lambda: self.screen.field.active)
        return result

    def test_value_editor_keeps_chat_draft_and_history_separate(self):
        self.pipe.send_text('unsent draft')
        self.until(lambda: self.screen.composer.text == 'unsent draft')
        transcript = self.screen.transcript.text
        result = self.edit_value()
        self.assertIn('32768', self.screen.field.hint)
        self.assertFalse(self.screen.commands_visible())
        self.pipe.send_text('65536\r')
        self.assertEqual(result.get(timeout=5), 65536)
        self.assertEqual(self.screen.composer.text, 'unsent draft')
        self.assertEqual(self.screen.transcript.text, transcript)
        self.assertEqual(list(self.screen.composer.buffer.history.get_strings()), [])
        result = self.ask()
        self.pipe.send_text('\r')
        self.assertEqual(result.get(timeout=5), 'unsent draft')

    def test_value_editor_blank_escape_control_c_and_shutdown_keep_current(self):
        for key in ('\r', '\x1b', '\x03', '\x04'):
            with self.subTest(key=repr(key)):
                result = self.edit_value()
                self.pipe.send_text(key)
                self.assertIsNone(result.get(timeout=5))
                self.assertFalse(self.screen.field.active)
        result = self.edit_value()
        self.screen.close()
        self.assertIsNone(result.get(timeout=5))
        self.assertIsNone(self.screen.edit_value('Closed', 1, '', int))

    def test_value_editor_resize_blocks_hidden_submission_and_preserves_input(self):
        from prompt_toolkit.data_structures import Size
        result = self.edit_value()
        self.pipe.send_text('65536')
        self.until(lambda: self.screen.field.editor.text == '65536')
        self.output.size = Size(rows=10, columns=35)
        self.screen.app.invalidate()
        self.pipe.send_text('\r')
        time.sleep(.15)
        self.assertTrue(result.empty())
        self.assertEqual(self.screen.field.editor.text, '65536')
        self.output.size = Size(rows=28, columns=100)
        self.screen.app.invalidate()
        self.pipe.send_text('\r')
        self.assertEqual(result.get(timeout=5), 65536)
        result = self.edit_value()
        self.output.size = Size(rows=10, columns=35)
        self.screen.app.invalidate()
        self.pipe.send_text('\x1b')
        self.assertIsNone(result.get(timeout=5))

    def test_value_editor_interrupted_wait_restores_chat_focus(self):
        with patch.object(self.screen.field.pending, 'get', side_effect=KeyboardInterrupt):
            with self.assertRaises(KeyboardInterrupt):
                self.screen.edit_value('Context tokens', 32768, 'Enter a whole number.', int)
        settled = threading.Event()
        self.screen._on_ui(settled.set)
        self.assertTrue(settled.wait(5))
        self.assertFalse(self.screen.field.active)
        self.assertTrue(self.screen.app.layout.has_focus(self.screen.composer))

    def test_settings_keyboard_retries_invalid_values_and_saves_only_on_confirmation(self):
        from local_harness.config import save_settings, saved_settings
        from local_harness.profile_editor import edit_model_profile
        from local_harness.profile_store import PROFILE_FIELDS
        path = Path(self.directory.name) / 'settings.json'
        save_settings(RuntimeConfig(state_dir=self.directory.name, context_tokens=32768), path)
        config = RuntimeConfig.from_env(path)
        original = path.read_bytes()
        manager = Mock()
        manager.inventory.return_value = {'models': [{'key': 'fixture', 'name': 'Fixture', 'instances': []}]}
        result = queue.Queue()

        def edit():
            try:
                result.put(edit_model_profile(config, 'fixture', self.screen))
            except BaseException as exc:
                result.put(exc)

        with patch('local_harness.profile_editor.ModelManager', return_value=manager):
            threading.Thread(target=edit, daemon=True).start()
            self.until(lambda: self.screen.picker.active)
            self.pipe.send_text('\r')
            self.until(lambda: self.screen.picker.active and self.screen.picker.title == 'Context tokens')
            self.assertTrue(any('64K' in text for _, text in self.screen.picker.options))
            self.pipe.send_text('\x1b[B' * 5 + '\r')
            self.until(lambda: self.screen.field.active)
            self.pipe.send_text('64k\r')
            self.until(lambda: bool(self.screen.field.error))
            self.assertIn('whole number', self.screen.field.error)
            self.assertTrue(result.empty())
            self.assertEqual(self.screen.field.editor.text, '64k')
            self.pipe.send_text('\x1565536\r')
            self.until(lambda: self.screen.picker.active)
            self.assertEqual(path.read_bytes(), original)
            self.assertIn('65536', self.screen.picker.options[0][1])
            self.pipe.send_text('\x1b[B\x1b[B\r')
            self.until(lambda: self.screen.picker.active and self.screen.picker.title == 'Temperature')
            self.pipe.send_text('\x1b[B' * 5 + '\r')
            self.until(lambda: self.screen.field.active)
            self.pipe.send_text('2.1\r')
            self.until(lambda: bool(self.screen.field.error))
            self.pipe.send_text('\x150.35\r')
            self.until(lambda: self.screen.picker.active)
            self.assertEqual(self.screen.picker.index, 2)
            self.assertEqual(path.read_bytes(), original)
            self.pipe.send_text('\x1b[B' * (len(PROFILE_FIELDS) - 2) + '\r')
            saved = result.get(timeout=5)
        self.assertIsInstance(saved, dict)
        profile = saved_settings(path).model_profiles['fixture']
        self.assertEqual(profile['context_tokens'], 65536)
        self.assertEqual(profile['temperature'], .35)
        self.assertNotIn('You\n', self.screen.transcript.text)
        manager.adapter.close.assert_called_once()

    def test_chat_settings_keyboard_preserves_pending_values_and_separate_saved_chats(self):
        from local_harness.thread_editor import edit_thread
        from local_harness.thread_settings import ensure_thread, thread_defaults, view_thread
        config = RuntimeConfig(state_dir=self.directory.name)
        defaults = thread_defaults(config)
        records = Path(self.directory.name) / 'thread-settings'
        self.pipe.send_text('unsent chat draft')
        self.until(lambda: self.screen.composer.text == 'unsent chat draft')

        def edit(session_id):
            result = queue.Queue()
            def run():
                try: result.put(edit_thread(config, session_id, defaults, self.screen))
                except BaseException as exc: result.put(exc)
            threading.Thread(target=run, daemon=True).start()
            return result

        def choose(title, value):
            self.until(lambda: self.screen.picker.active and self.screen.picker.title == title)
            index = next(index for index, (key, _) in enumerate(self.screen.picker.options) if key == value)
            distance = index - self.screen.picker.index
            self.pipe.send_text(('\x1b[B' if distance >= 0 else '\x1b[A') * abs(distance) + '\r')

        result = edit(None)
        choose('Chat settings', 0)
        choose('Context tokens', 65536)
        choose('Chat settings', 1)
        choose('Maximum output tokens', 512)
        choose('Chat settings', 2)
        choose('Temperature', 'custom')
        self.until(lambda: self.screen.field.active)
        self.pipe.send_text('0.35\r')
        self.until(lambda: self.screen.picker.active and self.screen.picker.title == 'Chat settings')
        self.assertFalse(records.exists())
        self.assertEqual(defaults, thread_defaults(config))
        choose('Chat settings', 'save')
        pending = result.get(timeout=5)
        self.assertEqual(pending, {'context_tokens': 65536, 'max_output_tokens': 512, 'temperature': .35,
                                   'tool_catalog': 'auto'})
        self.assertFalse(records.exists(), 'A pending chat must not create a synthetic session record')

        ensure_thread(config, 'session-a', pending)
        other = ensure_thread(config, 'session-b', defaults)
        original = (records / 'session-a.json').read_bytes()
        result = edit('session-a')
        self.until(lambda: self.screen.picker.active and self.screen.picker.title == 'Chat settings')
        self.assertIn('65536', self.screen.picker.options[0][1])
        choose('Chat settings', 0)
        choose('Context tokens', 'custom')
        self.until(lambda: self.screen.field.active)
        self.pipe.send_text('49152\r')
        self.until(lambda: self.screen.picker.active and self.screen.picker.title == 'Chat settings')
        self.assertEqual((records / 'session-a.json').read_bytes(), original)
        choose('Chat settings', 'save')
        saved = result.get(timeout=5)
        self.assertEqual(saved, {**pending, 'context_tokens': 49152})
        self.assertEqual(view_thread(config, 'session-a')['settings'], saved)
        self.assertEqual(view_thread(config, 'session-b'), other)
        self.assertEqual(self.screen.composer.text, 'unsent chat draft')
        self.assertTrue(self.screen.pending.empty())

        original = (records / 'session-a.json').read_bytes()
        result = edit('session-a')
        choose('Chat settings', 0)
        choose('Context tokens', 8192)
        choose('Chat settings', 'cancel')
        self.assertIsNone(result.get(timeout=5))
        self.assertEqual((records / 'session-a.json').read_bytes(), original)


    def test_resize_blocks_hidden_submission_and_keeps_draft(self):
        from prompt_toolkit.data_structures import Size
        result = self.ask()
        self.pipe.send_text('keep this draft')
        self.until(lambda: self.screen.composer.text == 'keep this draft')
        self.output.size = Size(rows=10, columns=35)
        self.screen.app.invalidate()
        self.pipe.send_text('\r')
        time.sleep(.15)
        self.assertTrue(result.empty())
        self.assertEqual(self.screen.composer.text, 'keep this draft')
        self.output.size = Size(rows=28, columns=100)
        self.screen.app.invalidate()
        self.pipe.send_text('\r')
        self.assertEqual(result.get(timeout=5), 'keep this draft')

    def test_busy_draft_is_not_sent_until_next_prompt(self):
        result = self.ask()
        self.pipe.send_text('first\r')
        self.assertEqual(result.get(timeout=5), 'first')
        self.pipe.send_text('next draft\r')
        self.until(lambda: self.screen.composer.text == 'next draft')
        self.assertTrue(self.screen.pending.empty())
        result = self.ask()
        self.pipe.send_text('\r')
        self.assertEqual(result.get(timeout=5), 'next draft')

    def test_detail_toggle_keeps_errors_visible_and_removes_controls(self):
        self.screen.say('Tool: read')
        self.screen.say('internal arguments', detail=True)
        self.screen.say('Error: unavailable\x1b[2J\x07')
        self.until(lambda: 'Error: unavailable' in self.screen.transcript.text)
        self.assertNotIn('internal arguments', self.screen.transcript.text)
        self.assertNotIn('\x1b', self.screen.transcript.text)
        self.pipe.send_text('\x1bOQ')
        self.until(lambda: 'internal arguments' in self.screen.transcript.text)

    def test_messages_activity_and_browser_details_are_distinct(self):
        from local_harness.terminal_chat import TerminalTurn
        turn = TerminalTurn(view=self.screen)
        self.screen.browser_notice('Browser ready: http://127.0.0.1:8765/?token=FIXTURE_SECRET\nOpen it with qode web.')
        self.screen.message('user', 'hi\nAssistant')
        self.screen.warning('Memory budget exceeded')
        turn.output('stdout', '{"type":"tool_call","tool":"read"}')
        turn.output('stdout', '{"type":"final","text":"Hello."}')
        self.until(lambda: 'Hello.' in self.screen.transcript.text)
        text = self.screen.transcript.text
        self.assertIn('System\n', text)
        self.assertIn('You\nhi\nAssistant', text)
        self.assertIn('Tool activity\n', text)
        self.assertIn('Warning\nMemory budget exceeded', text)
        self.assertIn('Assistant\nHello.', text)
        self.assertNotIn('FIXTURE_SECRET', text)
        self.pipe.send_text('\x1bOQ')
        self.until(lambda: 'FIXTURE_SECRET' in self.screen.transcript.text)

    def test_idle_ctrl_c_clears_input_and_tab_completes_command(self):
        result = self.ask()
        self.pipe.send_text('unsent')
        self.until(lambda: self.screen.composer.text == 'unsent')
        self.pipe.send_text('\x03')
        self.until(lambda: not self.screen.composer.text)
        self.assertTrue(result.empty())
        self.pipe.send_text('/sta\t\r')
        self.assertEqual(result.get(timeout=5), '/status')

    def test_slash_opens_menu_filters_and_runs_selected_command(self):
        result = self.ask()
        self.pipe.send_text('/')
        self.until(self.screen.commands_visible)
        menu = ''.join(text for _, text in self.screen.command_fragments())
        self.assertIn('/resume ID', menu)
        self.assertIn('Choose a model', menu)
        self.assertTrue(result.empty())
        self.pipe.send_text('s')
        self.until(lambda: self.screen.composer.text == '/s')
        menu = ''.join(text for _, text in self.screen.command_fragments())
        self.assertIn('/session', menu)
        self.assertIn('/status', menu)
        self.assertNotIn('/resume', menu)
        self.pipe.send_text('\x1b[B\r')
        self.assertEqual(result.get(timeout=5), '/status')

    def test_tab_fills_at_cursor_end_without_running_and_enter_requests_resume_id(self):
        result = self.ask()
        self.pipe.send_text('/res\r')
        self.until(lambda: self.screen.composer.text == '/resume ')
        self.assertFalse(self.screen.commands_visible())
        self.assertTrue(result.empty())
        self.pipe.send_text('session-old\r')
        self.assertEqual(result.get(timeout=5), '/resume session-old')
        result = self.ask()
        self.pipe.send_text('/qui\t')
        self.until(lambda: self.screen.composer.text == '/exit')
        self.assertEqual(self.screen.composer.buffer.cursor_position, len('/exit'))
        self.assertTrue(result.empty())
        self.pipe.send_text('\r')
        self.assertEqual(result.get(timeout=5), '/exit')

    def test_escape_preserves_text_and_editing_reopens_menu(self):
        result = self.ask()
        self.pipe.send_text('/he')
        self.until(self.screen.commands_visible)
        self.pipe.send_text('\x1b')
        self.until(lambda: self.screen.commands_dismissed)
        self.assertEqual(self.screen.composer.text, '/he')
        self.assertFalse(self.screen.commands_visible())
        self.assertTrue(result.empty())
        self.pipe.send_text('l')
        self.until(lambda: self.screen.composer.text == '/hel')
        self.assertTrue(self.screen.commands_visible())
        self.pipe.send_text('\x1b\r')  # Alt+Enter still inserts a newline with the menu open.
        self.until(lambda: self.screen.composer.text == '/hel\n')
        self.assertFalse(self.screen.commands_visible())
        self.assertTrue(result.empty())

    def test_filter_resets_selection_and_unknown_commands_do_not_complete(self):
        from local_harness.terminal_commands import COMMANDS
        result = self.ask()
        self.pipe.send_text('/\x1b[A')
        self.until(lambda: self.screen.command_index == len(COMMANDS) - 1)
        self.pipe.send_text('mo')
        self.until(lambda: self.screen.composer.text == '/mo')
        self.assertEqual(self.screen.command_index, 0)
        self.pipe.send_text('\t')
        self.until(lambda: self.screen.composer.text == '/models')
        self.assertTrue(result.empty())
        self.pipe.send_text('\x03/pla\t')
        self.until(lambda: self.screen.composer.text == '/pla')
        self.assertIn('No matching command', ''.join(text for _, text in self.screen.command_fragments()))
        self.assertTrue(result.empty())
        self.pipe.send_text('\r')
        self.assertEqual(result.get(timeout=5), '/pla')

    def test_small_menu_scrolls_selected_choice_and_blocks_hidden_selection(self):
        from local_harness.terminal_commands import COMMANDS
        from prompt_toolkit.data_structures import Size
        result = self.ask()
        self.output.size = Size(rows=28, columns=60)
        height = self.screen.minimum_height()
        self.output.size = Size(rows=height, columns=60)
        self.screen.app.invalidate()
        self.pipe.send_text('/\x1b[A')
        self.until(lambda: self.screen.command_index == len(COMMANDS) - 1)
        self.assertEqual(self.screen.command_height(), 2)
        menu = ''.join(text for _, text in self.screen.command_fragments())
        self.assertIn('> /exit', menu)
        self.assertNotIn('/help', menu)
        self.output.size = Size(rows=height - 1, columns=60)
        self.screen.app.invalidate()
        self.pipe.send_text('\t\r')
        time.sleep(.15)
        self.assertTrue(result.empty())
        self.assertEqual(self.screen.composer.text, '/')
        self.output.size = Size(rows=height, columns=60)
        self.screen.app.invalidate()
        self.pipe.send_text('\r')
        self.assertEqual(result.get(timeout=5), '/exit')

    def test_command_drafted_during_work_waits_for_next_prompt(self):
        result = self.ask()
        self.pipe.send_text('task\r')
        self.assertEqual(result.get(timeout=5), 'task')
        self.pipe.send_text('/new\r')
        self.until(lambda: self.screen.composer.text == '/new')
        self.assertTrue(self.screen.pending.empty())
        result = self.ask()
        self.assertTrue(result.empty())
        self.pipe.send_text('\r')
        self.assertEqual(result.get(timeout=5), '/new')

    def test_command_menu_does_not_intercept_arguments_or_multiline_editing(self):
        result = self.ask()
        self.pipe.send_text('/resume session-old')
        self.until(lambda: self.screen.composer.text == '/resume session-old')
        self.assertFalse(self.screen.commands_visible())
        self.pipe.send_text('\x03first\n/help')
        self.until(lambda: self.screen.composer.text == 'first\n/help')
        self.assertFalse(self.screen.commands_visible())
        self.pipe.send_text('\x1b[A')
        self.until(lambda: self.screen.composer.buffer.document.cursor_position_row == 0)
        self.assertTrue(result.empty())

    def pick(self):
        result = queue.Queue()
        threading.Thread(target=lambda: result.put(self.screen.choose('Model', [
            ('first', 'Qwen 3.5 9B (Q6_K)  ✓'), ('second', 'Qwen 3.5 9B (Q8_0)')], 'first')), daemon=True).start()
        self.until(lambda: self.screen.picker.active)
        return result

    def test_model_picker_selects_without_adding_inventory_or_touching_draft(self):
        self.pipe.send_text('unsent draft')
        self.until(lambda: self.screen.composer.text == 'unsent draft')
        transcript = self.screen.transcript.text
        result = self.pick()
        self.assertIn('✓', ''.join(text for _, text in self.screen.picker.fragments()))
        self.pipe.send_text('ignored\x1b[B\r')
        self.assertEqual(result.get(timeout=5), 'second')
        self.assertEqual(self.screen.transcript.text, transcript)
        self.assertEqual(self.screen.composer.text, 'unsent draft')

    def test_picker_escape_and_shutdown_unblock_without_selection(self):
        result = self.pick()
        self.pipe.send_text('\x1b')
        self.assertIsNone(result.get(timeout=5))
        result = self.pick()
        self.screen.close()
        self.assertIsNone(result.get(timeout=5))
        self.assertIsNone(self.screen.choose('Model', [('first', 'First')]))

    def test_picker_resize_never_accepts_a_hidden_model(self):
        from prompt_toolkit.data_structures import Size
        result = self.pick()
        self.output.size = Size(rows=10, columns=35)
        self.screen.app.invalidate()
        self.pipe.send_text('\r')
        time.sleep(.15)
        self.assertTrue(result.empty())
        self.output.size = Size(rows=28, columns=100)
        self.screen.app.invalidate()
        self.pipe.send_text('\r')
        self.assertEqual(result.get(timeout=5), 'first')

    def approval(self, details='Tool: bash\nReason: Write outside the workspace.\nArguments: touch /fixture', cancelled=None):
        result = queue.Queue()
        threading.Thread(target=lambda: result.put(self.screen.approval(details, cancelled=cancelled)),
                         daemon=True).start()
        self.until(lambda: self.screen.picker.active)
        return result

    def test_approval_during_work_preserves_draft_and_rejects_by_default(self):
        self.screen.status('Working')
        self.pipe.send_text('unsent draft')
        self.until(lambda: self.screen.composer.text == 'unsent draft')
        transcript = self.screen.transcript.text
        result = self.approval()
        self.pipe.send_text('ignored\r')
        self.assertEqual(result.get(timeout=5), 'rejected')
        self.until(lambda: not self.screen.picker.active)
        self.assertEqual(self.screen.composer.text, 'unsent draft')
        self.assertEqual(self.screen.transcript.text, transcript)
        self.assertTrue(self.screen.pending.empty())
        self.assertEqual(list(self.screen.composer.buffer.history.get_strings()), [])
        self.until(lambda: self.screen.state == 'Working')
        result = self.approval()
        self.pipe.send_text('\x1b[B\r')
        self.assertEqual(result.get(timeout=5), 'allowed-once')

    def test_approval_escape_rejects_and_control_c_interrupts_task(self):
        import signal
        result = self.approval()
        self.pipe.send_text('\x1b')
        self.assertEqual(result.get(timeout=5), 'rejected')
        result = self.approval()
        with patch('local_harness.terminal_screen.os.kill') as stop:
            self.pipe.send_text('\x03')
            self.assertEqual(result.get(timeout=5), 'cancelled')
            self.until(lambda: stop.called)
            stop.assert_called_once_with(os.getpid(), signal.SIGINT)

    def test_withdrawn_approval_closes_without_consuming_next_answer(self):
        cancelled = threading.Event()
        result = self.approval(cancelled=cancelled)
        cancelled.set()
        self.assertEqual(result.get(timeout=5), 'cancelled')
        self.until(lambda: not self.screen.picker.active)
        result = self.approval()
        self.pipe.send_text('\r')
        self.assertEqual(result.get(timeout=5), 'rejected')
        result = self.approval()
        self.screen.close()
        self.assertIsNone(result.get(timeout=5))

    def test_interrupted_approval_wait_hides_modal_without_changing_the_draft(self):
        self.pipe.send_text('draft')
        self.until(lambda: self.screen.composer.text == 'draft')
        pending = Mock()
        pending.get.side_effect = KeyboardInterrupt
        with patch('local_harness.terminal_picker.queue.Queue', return_value=pending):
            with self.assertRaises(KeyboardInterrupt):
                self.screen.approval('Tool: bash\nAction: fixture')
        settled = threading.Event()
        self.screen._on_ui(settled.set)
        self.assertTrue(settled.wait(5))
        self.assertFalse(self.screen.picker.active)
        self.assertEqual(self.screen.composer.text, 'draft')

    def test_approval_long_action_scrolls_without_clipping_or_sending_a_draft(self):
        details = '\n'.join(f'Line {index:03}: ' + 'x' * 110 for index in range(60)) + '\nFINAL ACTION'
        result = self.approval(details)
        self.assertNotIn('FINAL ACTION', ''.join(text for _, text in self.screen.picker.fragments()))
        self.pipe.send_text('\x1b[6~')
        self.until(lambda: self.screen.picker.detail_offset > 0)
        self.pipe.send_text('\x1b[F')
        self.until(lambda: 'FINAL ACTION' in ''.join(text for _, text in self.screen.picker.fragments()))
        self.pipe.send_text('\x1b[H')
        self.until(lambda: self.screen.picker.detail_offset == 0)
        self.assertEqual(self.screen.picker.details, details)
        self.pipe.send_text('\x1b')
        self.assertEqual(result.get(timeout=5), 'rejected')
        self.assertTrue(self.screen.pending.empty())

    def test_approval_resize_never_accepts_a_hidden_action(self):
        from prompt_toolkit.data_structures import Size
        result = self.approval()
        self.pipe.send_text('\x1b[B')
        self.until(lambda: self.screen.picker.index == 1)
        self.output.size = Size(rows=12, columns=35)
        self.screen.app.invalidate()
        self.pipe.send_text('\r')
        time.sleep(.15)
        self.assertTrue(result.empty())
        self.output.size = Size(rows=28, columns=100)
        self.screen.app.invalidate()
        self.pipe.send_text('\r')
        self.assertEqual(result.get(timeout=5), 'allowed-once')
        result = self.approval()
        self.output.size = Size(rows=12, columns=35)
        self.screen.app.invalidate()
        self.pipe.send_text('\x1b')
        self.assertEqual(result.get(timeout=5), 'rejected')

    def test_model_progress_keeps_draft_and_replaces_percentage_during_verification(self):
        result = self.ask()
        self.pipe.send_text('/models\r')
        self.assertEqual(result.get(timeout=5), '/models')
        self.screen.model_operation({'phase': 'loading', 'progress': .42, 'elapsed_seconds': 2}, 'Second model')
        self.until(lambda: self.screen.model_activity.job is not None)
        self.pipe.send_text('draft during loading')
        self.until(lambda: self.screen.composer.text == 'draft during loading')
        text = ''.join(text for _, text in self.screen.model_activity.fragments())
        self.assertIn('Switching to Second model', text)
        self.assertIn('42%', text)
        self.assertNotIn('42%', self.screen.transcript.text)
        self.screen.model_operation({'phase': 'verifying', 'progress': 1}, 'Second model')
        self.until(lambda: self.screen.model_activity.job['phase'] == 'verifying')
        self.assertNotIn('%', ''.join(text for _, text in self.screen.model_activity.fragments()))
        self.pipe.send_text('\r')
        time.sleep(.1)
        self.assertTrue(self.screen.pending.empty())
        self.screen.model_operation(None)
        self.until(lambda: self.screen.model_activity.job is None)
        self.assertEqual(self.screen.composer.text, 'draft during loading')

    def test_left_opens_chats_only_with_empty_idle_input(self):
        result = self.ask()
        self.pipe.send_text('abc\x1b[D')
        self.until(lambda: self.screen.composer.buffer.cursor_position == 2)
        self.assertTrue(result.empty())
        self.pipe.send_text('\x03\x1b[D')
        self.assertEqual(result.get(timeout=5), '/chats')
        self.assertEqual(self.screen.composer.text, '')
        self.pipe.send_text('\x1b[D')
        time.sleep(.1)
        self.assertTrue(self.screen.pending.empty())

    def test_chat_picker_groups_workspaces_and_restores_composer_on_escape(self):
        result = queue.Queue()
        options = [('new', 'New conversation'), ('old', 'Continue this chat')]
        groups = {'old': '/a/project/with/a/long/path/to/the/workspace'}
        threading.Thread(target=lambda: result.put(self.screen.choose_chat('Chats', options, 'old', groups)), daemon=True).start()
        self.until(self.screen.chats_visible)
        text = ''.join(value for _, value in self.screen.picker.fragments())
        self.assertIn('/a/project/with/a/long/path/to/the/workspace', text)
        self.assertIn('Continue this chat', text)
        self.pipe.send_text('\x1b')
        self.assertIsNone(result.get(timeout=5))
        self.assertFalse(self.screen.chats_visible())

    def test_opening_chat_replaces_transcript_and_displays_workspace(self):
        self.screen.say('Previous chat')
        self.screen.conversation({'id': 'saved-chat', 'cwd': '/other/project', 'truncated': False,
                                  'messages': [{'role': 'user', 'text': 'Earlier question'},
                                               {'role': 'assistant', 'text': 'Earlier answer\x1b[2J'}]})
        self.until(lambda: self.screen.session_id == 'saved-chat')
        self.assertEqual(self.screen.details['workspace'], '/other/project')
        self.assertIn('Earlier answer', self.screen.transcript.text)
        self.assertNotIn('Previous chat', self.screen.transcript.text)
        self.assertNotIn('\x1b', self.screen.transcript.text)

    def test_busy_ctrl_c_requests_the_existing_signal_cleanup(self):
        import signal
        result = self.ask()
        self.pipe.send_text('task\r')
        self.assertEqual(result.get(timeout=5), 'task')
        with patch('local_harness.terminal_screen.os.kill') as stop:
            self.pipe.send_text('\x03')
            self.until(lambda: stop.called)
            stop.assert_called_once_with(os.getpid(), signal.SIGINT)

    def test_close_restores_renderer_and_unblocks_pending_input(self):
        result = self.ask()
        self.screen.close()
        self.assertFalse(self.screen.thread.is_alive())
        self.assertIsInstance(result.get(timeout=5), EOFError)


@unittest.skipUnless(AVAILABLE and os.environ.get('QODE_TEST_DEEPSEEK') == '1',
                     'set QODE_TEST_DEEPSEEK=1 for native full-screen verification')
class NativeTerminalScreenTests(unittest.TestCase):
    def test_native_followup_and_draft_through_real_terminal(self):
        import fcntl
        import http.server
        import json
        import pty
        import select
        import struct
        import subprocess
        import sys
        from local_harness.config import save_settings
        from local_harness.executables import default_deepseek_executable
        root = Path(__file__).resolve().parents[1]
        requests = []
        accepted, release = threading.Event(), threading.Event()
        class Handler(http.server.BaseHTTPRequestHandler):
            def log_message(self, *args): pass
            def do_POST(self):
                data = json.loads(self.rfile.read(int(self.headers['Content-Length'])))
                requests.append(data)
                self.send_response(200)
                self.send_header('Content-Type', 'text/event-stream')
                self.end_headers()
                for delta, reason in [({'role': 'assistant', 'content': 'TERMINAL_UI_'}, None),
                                      ({'content': 'OK'}, None), ({}, 'stop')]:
                    event = {'id': 'test', 'object': 'chat.completion.chunk', 'created': 1, 'model': data['model'],
                             'choices': [{'index': 0, 'delta': delta, 'finish_reason': reason}]}
                    self.wfile.write(('data: ' + json.dumps(event) + '\n\n').encode())
                    self.wfile.flush()
                    if len(requests) == 1 and delta.get('content') == 'TERMINAL_UI_':
                        accepted.set()
                        release.wait(10)
                self.wfile.write(b'data: [DONE]\n\n')
                self.wfile.flush()
        server = http.server.ThreadingHTTPServer(('127.0.0.1', 0), Handler)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        with tempfile.TemporaryDirectory() as directory:
            config = RuntimeConfig(state_dir=str(Path(directory) / 'state'), model='fixture',
                                   executable=default_deepseek_executable(),
                                   endpoint=f'http://127.0.0.1:{server.server_port}/v1')
            path = Path(directory) / 'config.json'
            save_settings(config, path)
            script = '''import sys
sys.path[:0] = [sys.argv[1], sys.argv[1] + '/tests']
import cli
from test_deepseek import fixture_manager
from local_harness.config import RuntimeConfig
import local_harness.model_relay as relay
relay.ModelManager = lambda config: fixture_manager(config)
import local_harness.model_picker as picker
picker.ModelManager = relay.ModelManager
import local_harness.model_monitor as monitor
monitor.ModelManager = relay.ModelManager
raise SystemExit(cli.main(['--no-web', '--config', sys.argv[2]]))
'''
            master, slave = pty.openpty()
            fcntl.ioctl(slave, 0x5414, struct.pack('HHHH', 30, 110, 0, 0))
            process = subprocess.Popen([sys.executable, '-c', script, str(root), str(path)], cwd=directory,
                                       stdin=slave, stdout=slave, stderr=slave,
                                       env={**os.environ, 'TERM': 'xterm-256color'})
            os.close(slave)
            transcript = bytearray()
            def until(marker, offset=0, *, redraw=False):
                end = time.monotonic() + 15
                next_redraw = time.monotonic() + .5
                while marker not in transcript[offset:] and time.monotonic() < end:
                    if redraw and time.monotonic() >= next_redraw:
                        # A raw PTY capture cannot reconstruct incremental screen updates.
                        os.write(master, b'\x0c')
                        next_redraw = time.monotonic() + .5
                    if select.select([master], [], [], .1)[0]:
                        try: transcript.extend(os.read(master, 65536))
                        except OSError: break
                self.assertIn(marker, transcript[offset:], transcript.decode(errors='replace')[-2000:])
                return transcript.index(marker, offset) + len(marker)
            try:
                until(b'Enter send')
                self.assertIn(b'\x1b[?1000h', transcript)
                self.assertIn(b'\x1b[?1006h', transcript)
                os.write(master, b'/')
                from local_harness.terminal_commands import COMMANDS
                until(f'Commands  1/{len(COMMANDS)}'.encode())
                os.write(master, b's\x1b[B')
                until(b'Commands  2/3')
                os.write(master, b'\r')
                until(b'Chat context budget:', redraw=True)
                self.assertEqual(requests, [])
                os.write(master, b'/pla\r')
                until(b'Unknown command.', redraw=True)
                self.assertEqual(requests, [])
                os.write(master, b'/models\r')
                until(b'Fixture Model', redraw=True)
                os.write(master, b'\x1b')
                # The composer can render before the main loop accepts input again.
                until(b'Ready', len(transcript), redraw=True)
                self.assertEqual(requests, [])
                os.write(master, b'Remember FULLSCREEN_ALPHA.\r')
                deadline = time.monotonic() + 10
                while not accepted.is_set() and time.monotonic() < deadline:
                    if select.select([master], [], [], .1)[0]:
                        try: transcript.extend(os.read(master, 65536))
                        except OSError: break
                self.assertTrue(accepted.is_set(), transcript.decode(errors='replace')[-3000:])
                until(b'TERMINAL_UI_', redraw=True)
                until(b'Assistant (streaming)', redraw=True)
                self.assertFalse(release.is_set())
                os.write(master, b'Repeat the previous marker.')
                release.set()
                end = until(b'TERMINAL_UI_OK', redraw=True)
                until(b'Ready', end)
                self.assertEqual(len(requests), 1)
                os.write(master, b'\r')
                end = until(b'TERMINAL_UI_OK', end)
                until(b'Ready', end)
                self.assertEqual(len(requests), 2)
                self.assertIn('FULLSCREEN_ALPHA', json.dumps(requests[-1]['messages']))
                self.assertIn('Repeat the previous marker.', json.dumps(requests[-1]['messages']))
                os.write(master, b'/exit\r')
                self.assertEqual(process.wait(timeout=10), 0)
                from local_harness.inference_state import _records
                self.assertEqual(_records(config.state_dir), [])
            finally:
                release.set()
                if process.poll() is None:
                    process.terminate()
                    process.wait(timeout=15)
                os.close(master)
