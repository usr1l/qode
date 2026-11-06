"""Real terminal selection and restoration without user settings or services."""

from contextlib import redirect_stdout
import io
import os
import pty
import select
import signal
import subprocess
import sys
import termios
import threading
import time
import unittest
from unittest.mock import patch

from local_harness.prompts import ChoiceCancelled, ChoiceWithdrawn, _key, confirm, select_option


class PromptTests(unittest.TestCase):
    def test_plain_input_supports_numbers_defaults_and_explicit_confirmation(self):
        choices = [("linux", "Linux"), ("wsl-windows", "WSL with Windows")]
        with redirect_stdout(io.StringIO()) as output:
            self.assertEqual(select_option("Host", choices, "wsl-windows", ask=lambda _: ""), "wsl-windows")
            self.assertEqual(select_option("Host", choices, "linux", ask=lambda _: "2"), "wsl-windows")
            self.assertFalse(confirm("Install?", ask=lambda _: ""))
            self.assertTrue(confirm("Install?", ask=lambda _: "y"))
            with self.assertRaises(EOFError):
                confirm("Install?", ask=lambda _: (_ for _ in ()).throw(EOFError()))
            with self.assertRaises(ValueError):
                confirm("Install?", ask=lambda _: "maybe")
        self.assertNotIn("\x1b", output.getvalue())
        with patch("sys.stdin", io.StringIO("2\n")), redirect_stdout(io.StringIO()) as redirected:
            self.assertEqual(select_option("Host", choices, "linux"), "wsl-windows")
        self.assertNotIn("\x1b", redirected.getvalue())

    def terminal(self, expression, *, keys=b"", interrupt=None, fragmented=False, columns=80, lines=24,
                 no_color=None, withdraw_after=None, term='xterm-256color', verify_empty_input=False):
        program = """from local_harness.prompts import select_option,confirm,ChoiceWithdrawn
from local_harness.setup_workflow import _choose_context, _choose_output
from local_harness.config import RuntimeConfig
import threading
cancelled = threading.Event()
TIMER
try:
 result = EXPRESSION
 print('RESULT=' + str(result),flush=True)
except ChoiceWithdrawn:
 print('WITHDRAWN',flush=True)
except KeyboardInterrupt:
 print('CANCELLED',flush=True)
except EOFError:
 print('END_OF_INPUT',flush=True)
""".replace("EXPRESSION", expression).replace('TIMER',
            '' if withdraw_after is None else f'threading.Timer({withdraw_after!r}, cancelled.set).start()')
        master, slave = pty.openpty()
        original = termios.tcgetattr(slave)
        environment = {**os.environ, "TERM": term, "COLUMNS": str(columns), "LINES": str(lines)}
        if no_color is False:
            environment.pop("NO_COLOR", None)
        elif no_color:
            environment["NO_COLOR"] = "1"
        process = subprocess.Popen([sys.executable, "-c", program], stdin=slave, stdout=slave, stderr=slave,
                                   env=environment)
        output = b""
        def read_until(marker):
            nonlocal output
            deadline = time.monotonic() + 5
            while marker not in output and time.monotonic() < deadline:
                if select.select([master], [], [], .1)[0]:
                    output += os.read(master, 65536)
            self.assertIn(marker, output, output.decode(errors="replace"))
        try:
            read_until(b'Selection [' if term == 'dumb' else b"Resize" if columns < 20 or lines < 8
                       else b"Enter: confirm" if columns >= 50 else b"Up/Down:")
            if interrupt:
                process.send_signal(interrupt)
            elif fragmented:
                for byte in keys:
                    os.write(master, bytes([byte]))
                    time.sleep(.01)
            else:
                os.write(master, keys)
            expected = b'WITHDRAWN' if withdraw_after is not None else b"CANCELLED" if interrupt == signal.SIGINT or keys.endswith(b"\x1b") else b"END_OF_INPUT" if keys == b"\x04" else b"RESULT="
            if interrupt != signal.SIGTERM:
                read_until(expected)
            self.assertEqual(process.wait(timeout=5), 143 if interrupt == signal.SIGTERM else 0)
            while select.select([master], [], [], 0)[0]:
                output += os.read(master, 65536)
            self.assertEqual(termios.tcgetattr(slave), original, "Restore echo/canonical input for the shell")
            if verify_empty_input:
                os.write(master, b'\n')
                self.assertTrue(select.select([slave], [], [], 1)[0])
                self.assertEqual(os.read(slave, 100), b'\n', 'Do not pass withdrawn approval input to chat')
            if term != 'dumb':
                self.assertIn(b"\x1b[?25h", output, "Restore the cursor on every exit")
            return output
        finally:
            if process.poll() is None:
                process.kill()
            process.wait(timeout=5)
            os.close(master)
            os.close(slave)

    def test_arrows_and_fragmented_sequences_choose_values(self):
        expression = "select_option('Host', [('linux','Linux'),('wsl-windows','WSL with Windows')], 'linux')"
        output = self.terminal(expression, keys=b"\x1b[B\r", fragmented=True)
        self.assertIn(b"RESULT=wsl-windows", output)
        output = self.terminal(expression, keys=b"\x1bOA\r")
        self.assertIn(b"RESULT=wsl-windows", output)

    def test_withdrawal_unblocks_keyboard_and_numbered_prompts_without_input(self):
        expression = "select_option('Allow?', [('reject','Reject'),('allow','Allow once')], 'reject', cancelled=cancelled)"
        for term in ('xterm-256color', 'dumb'):
            with self.subTest(term=term):
                output = self.terminal(expression, keys=b'2', withdraw_after=.5, term=term, verify_empty_input=True)
                self.assertNotIn(b'RESULT=', output)

    def test_escape_and_control_c_have_distinct_cancellation_semantics(self):
        reader, writer = os.pipe()
        try:
            os.write(writer, b'\x1b')
            with self.assertRaises(ChoiceCancelled):
                _key(reader)
            os.write(writer, b'\x03')
            with self.assertRaises(KeyboardInterrupt) as caught:
                _key(reader)
            self.assertNotIsInstance(caught.exception, ChoiceCancelled)
        finally:
            os.close(reader)
            os.close(writer)

    def test_withdrawal_during_injected_plain_answer_cannot_confirm(self):
        cancelled = threading.Event()
        def ask(_):
            cancelled.set()
            return '2'
        with redirect_stdout(io.StringIO()), self.assertRaises(ChoiceWithdrawn):
            select_option('Allow?', [('reject', 'Reject'), ('allow', 'Allow once')],
                          'reject', ask=ask, cancelled=cancelled)

    def test_group_headers_are_not_selectable_in_terminal_or_plain_input(self):
        choices = [("qode", "Qode"), ("codex", "Codex CLI"), ("custom", "Custom...")]
        groups = {"qode": "Available locally", "codex": "Available locally", "custom": "Install or configure"}
        with redirect_stdout(io.StringIO()) as output:
            self.assertEqual(select_option("Harness", choices, "codex", groups=groups, ask=lambda _: "3"), "custom")
        self.assertIn("Install or configure\n  3. Custom...", output.getvalue())
        expression = f"select_option('Harness', {choices!r}, 'codex', groups={groups!r})"
        output = self.terminal(expression, keys=b"\x1b[B\r")
        self.assertIn(b"RESULT=custom", output)
        self.assertIn(b"Available locally", output)
        self.assertIn(b"Install or configure", output)

    def test_enter_uses_saved_choice_and_confirm_defaults_to_no(self):
        output = self.terminal("select_option('Host', [('linux','Linux'),('wsl-windows','Windows')], 'wsl-windows')", keys=b"\r")
        self.assertIn(b"RESULT=wsl-windows", output)
        self.assertIn(b"RESULT=False", self.terminal("confirm('Install?')", keys=b"\r"))
        self.assertIn(b"RESULT=True", self.terminal("confirm('Install?')", keys=b"\x1b[B\r"))

    def test_highlighted_choice_respects_no_color_without_changing_keyboard_behavior(self):
        expression = "select_option('Choose', [('first','First'),('second','Second')], 'first')"
        colorful = self.terminal(expression, keys=b"\x1b[B\r", no_color=False)
        self.assertIn(b"\x1b[1;36m> Second", colorful)
        self.assertIn(b"RESULT=second", colorful)
        plain = self.terminal(expression, keys=b"\x1b[B\r", no_color=True)
        self.assertNotRegex(plain, rb"\x1b\[[0-9;]*m")
        self.assertIn(b"RESULT=second", plain)

    def test_cancel_eof_and_signals_restore_terminal_without_approval(self):
        for keys, signum in [(b"\x1b", None), (b"\x04", None), (b"", signal.SIGINT), (b"", signal.SIGTERM)]:
            with self.subTest(keys=keys, signal=signum):
                output = self.terminal("confirm('Install?')", keys=keys, interrupt=signum)
                self.assertNotIn(b"RESULT=True", output)

    def test_large_menu_scrolls_in_small_terminal_and_sanitizes_model_names(self):
        expression = "select_option('Model', [(str(i),'model-' + str(i) + '\\x1b[2J\\n' + 'x'*80) for i in range(30)], '19')"
        output = self.terminal(expression, keys=b"\x1b[F\x1b[A\r", columns=40, lines=8)
        self.assertIn(b"RESULT=28", output)
        self.assertNotIn(b"\x1b[2J", output)

    def test_narrow_menu_keeps_all_keyboard_instructions_readable(self):
        expression = "select_option('Choose', [('first','A long first model name to wrap'),('second','A long second model name to wrap')], 'first')"
        output = self.terminal(expression, keys=b"\x1b[B\r", columns=28, lines=8, no_color=False)
        self.assertIn(b"RESULT=second", output)
        for instruction in (b"Up/Down: select", b"Enter: confirm", b"Esc: cancel"):
            self.assertIn(instruction, output)
        self.assertNotIn(b"\x1b[2m", output)
        output = self.terminal(expression, keys=b"\x1b", columns=20, lines=8, no_color=True)
        self.assertIn(b"CANCELLED", output)
        self.assertIn(b"Esc: cancel", output)

    def test_too_small_terminal_does_not_confirm_an_unseen_choice(self):
        output = self.terminal("confirm('Install?')", keys=b"\r\x1b", columns=10, lines=8, no_color=True)
        self.assertIn(b"Resize", output)
        self.assertIn(b"CANCELLED", output)
        self.assertNotIn(b"RESULT=", output)

    def test_context_presets_custom_entry_and_cancel_in_real_terminal(self):
        expression = "_choose_context(RuntimeConfig(), 262144)"
        self.assertIn(b"RESULT=16384", self.terminal(expression, keys=b"\x1b[A\r"))
        self.assertIn(b"RESULT=49152", self.terminal(expression, keys=b"\x1b[F\r49152\r"))
        self.assertIn(b"CANCELLED", self.terminal(expression, keys=b"\x1b"))

    def test_output_presets_custom_entry_and_cancel_in_real_terminal(self):
        expression = "_choose_output(RuntimeConfig(), 32768)"
        self.assertIn(b"RESULT=2048", self.terminal(expression, keys=b"\x1b[A\r"))
        self.assertIn(b"RESULT=6000", self.terminal(expression, keys=b"\x1b[F\r6000\r"))
        self.assertIn(b"CANCELLED", self.terminal(expression, keys=b"\x1b"))


if __name__ == "__main__":
    unittest.main()
