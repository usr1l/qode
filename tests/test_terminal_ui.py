"""Readable setup output and input compatibility without services or user state."""

from contextlib import contextmanager, redirect_stdout
import io
import os
import re
import unittest
from unittest.mock import patch

from local_harness.terminal_ui import ask_text, detail, note, section, styled


class _TTYOutput(io.StringIO):
    def isatty(self):
        return True


@contextmanager
def _display(*, columns=48, tty=False, no_color=False, term="xterm-256color"):
    output = _TTYOutput() if tty else io.StringIO()
    environment = {"COLUMNS": str(columns), "LINES": "24"}
    if term is not None:
        environment["TERM"] = term
    if no_color:
        environment["NO_COLOR"] = "1"
    with patch.dict(os.environ, environment, clear=True), redirect_stdout(output):
        yield output


def _sgr_codes(text):
    return [int(code) for group in re.findall(r"\x1b\[([0-9;]*)m", text)
            for code in group.split(";") if code]


class TerminalUITests(unittest.TestCase):
    def test_headings_and_instructions_use_normal_foreground_with_one_selection_accent(self):
        with _display(tty=True) as output:
            section("Connection")
            note("Use Enter to confirm and Esc to cancel.")
            title = output.getvalue()
            selected = styled("> Windows", "selected")
            helper = styled("Keyboard instructions", "muted")
        self.assertIn("Connection", title)
        self.assertIn("Use Enter to confirm and Esc to cancel.", title)
        self.assertIn(1, _sgr_codes(title), "Section headings retain a bold hierarchy")
        self.assertNotIn(2, _sgr_codes(title + helper), "Instructions must not use faint rendering")
        self.assertFalse(any(30 <= code <= 38 or 90 <= code <= 97 for code in _sgr_codes(title + helper)),
                         "Headings and helper text use the terminal's own foreground")
        self.assertTrue(any(code in {36, 96} for code in _sgr_codes(selected)))
        self.assertIn("> Windows", selected)

    def test_redirected_no_color_and_unsupported_terminals_remain_plain(self):
        for tty, no_color, term in ((False, False, "xterm-256color"), (True, True, "xterm-256color"),
                                   (True, False, "dumb"), (True, False, None)):
            with self.subTest(tty=tty, no_color=no_color, term=term), \
                    _display(tty=tty, no_color=no_color, term=term) as output:
                section("Model")
                note("Choose a downloaded model.")
                print(styled("> First model", "selected"))
                detail("Context", "32K")
            self.assertNotIn("\x1b", output.getvalue())
            self.assertIn("Model", output.getvalue())
            self.assertIn("32K", output.getvalue())

    def test_notes_wrap_prose_to_the_terminal_width_with_the_requested_indent(self):
        prose = "Keep related choices together and leave readable space between separate setup sections."
        with _display(columns=36) as output:
            note(prose, indent=4)
        lines = output.getvalue().splitlines()
        self.assertGreater(len(lines), 1)
        self.assertTrue(all(line.startswith("    ") and len(line) <= 36 for line in lines))
        self.assertEqual(" ".join(line.strip() for line in lines), prose)

    def test_notes_preserve_complete_paths_and_urls_without_terminal_controls(self):
        path = "/opt/a-long-installation-directory/with-another-directory/bin/harness"
        url = "https://example.invalid/documentation/a-long-guide-for-local-model-connections"
        with _display(columns=30) as output:
            note("Executable " + path + "\nGuide " + url + "\x1b[2J\x07")
        self.assertIn(path, output.getvalue())
        self.assertIn(url, output.getvalue())
        self.assertNotIn("\x1b", output.getvalue())
        self.assertNotIn("\x07", output.getvalue())

    def test_details_keep_short_values_compact_and_stack_long_literal_values(self):
        path = "/opt/long-installation-name/another-directory/bin/node"
        with _display(columns=32) as output:
            detail("Context", "32K")
            detail("Executable", path)
        lines = output.getvalue().splitlines()
        self.assertTrue(any("Context" in line and "32K" in line for line in lines))
        label_line = next(index for index, line in enumerate(lines) if "Executable" in line)
        value_line = next(index for index, line in enumerate(lines) if path in line)
        self.assertGreater(value_line, label_line)
        self.assertTrue(lines[value_line].startswith("  "))

    def test_text_entry_shows_the_complete_default_and_returns_raw_input(self):
        default = "/opt/long-installation-name/another-directory/bin/node"
        with _display(columns=32) as output, patch("sys.stdin", io.StringIO("  chosen path  \n")):
            reply = ask_text("Node executable", default)
        self.assertEqual(reply, "  chosen path  ")
        self.assertIn(default, output.getvalue())
        lines = output.getvalue().splitlines()
        label_line = next(index for index, line in enumerate(lines) if "Node executable" in line)
        value_line = next(index for index, line in enumerate(lines) if default in line)
        self.assertGreater(value_line, label_line)
        self.assertNotIn("\x1b", output.getvalue())
        with _display(), patch("sys.stdin", io.StringIO("\n")):
            self.assertEqual(ask_text("Node executable", default), "", "The caller applies blank-input defaults")

    def test_custom_input_callbacks_receive_legacy_plain_prompts(self):
        for default, expected in (("/usr/bin/node", "Executable [/usr/bin/node]: "),
                                  ("", "Executable []: "), (None, "Executable: ")):
            prompts = []
            def answer(prompt):
                prompts.append(prompt)
                return "  user value  "
            with self.subTest(default=default), _display(tty=True):
                self.assertEqual(ask_text("Executable", default, ask=answer), "  user value  ")
            self.assertEqual(prompts, [expected])
            self.assertNotIn("\x1b", prompts[0])

    def test_input_cancellation_and_end_of_input_propagate_without_accepting_a_default(self):
        for failure in (KeyboardInterrupt, EOFError):
            calls = []
            def cancelled(prompt):
                calls.append(prompt)
                raise failure()
            with self.subTest(failure=failure), _display(), self.assertRaises(failure):
                ask_text("Endpoint", "http://127.0.0.1:1234/v1", ask=cancelled)
            self.assertEqual(calls, ["Endpoint [http://127.0.0.1:1234/v1]: "])


if __name__ == "__main__":
    unittest.main()
