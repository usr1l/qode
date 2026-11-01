"""Small terminal presentation helpers with a plain-output fallback."""

import os
import sys

from .terminal_text import terminal_text

_STYLES = {"heading": "1;36", "label": "1", "selected": "1;36", "muted": "2"}


def styled(value, role="label"):
    text = terminal_text(value)
    if not sys.stdout.isatty() or os.environ.get("TERM") in {None, "", "dumb"} or "NO_COLOR" in os.environ:
        return text
    return "\x1b[" + _STYLES[role] + "m" + text + "\x1b[0m"


def section(title):
    print("\n" + styled(title, "heading"))


def note(text):
    for line in terminal_text(text).splitlines():
        print("  " + styled(line, "muted"))


def ask_text(label, default, *, ask=input):
    prompt = terminal_text(f"{label} [{default}]: ")
    print()
    return ask(styled(prompt) if ask is input else prompt)
