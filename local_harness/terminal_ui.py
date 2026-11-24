"""Small terminal presentation helpers with a plain-output fallback."""

import os
import shutil
import sys
import unicodedata

from .terminal_text import terminal_text

_STYLES = {"heading": "1", "label": "1", "selected": "1;36", "muted": ""}


def duration_ms_text(milliseconds):
    total = max(0, int(milliseconds))
    seconds, remainder = divmod(total, 1000)
    if not seconds and remainder:
        return f'{remainder}ms'
    minutes, seconds = divmod(seconds, 60)
    hours, minutes = divmod(minutes, 60)
    days, hours = divmod(hours, 24)
    parts = []
    if days:
        parts.append(f'{days}d')
    if parts or hours:
        parts.append(f'{hours}h')
    if parts or minutes:
        parts.append(f'{minutes}m')
    parts.append(f'{(seconds * 1000 + remainder) / 1000:g}s')
    return ' '.join(parts)


def elapsed_text(seconds):
    return duration_ms_text(int(seconds) * 1000)


def styled(value, role="label"):
    text = terminal_text(value)
    if (not _STYLES[role] or not sys.stdout.isatty()
            or os.environ.get("TERM") in {None, "", "dumb"} or "NO_COLOR" in os.environ):
        return text
    return "\x1b[" + _STYLES[role] + "m" + text + "\x1b[0m"


def section(title):
    print("\n" + styled(title, "heading"))


def text_width(value):
    return sum(0 if unicodedata.combining(c) else 2 if unicodedata.east_asian_width(c) in {"W", "F"} else 1
               for c in value)


def fit_text(value, columns):
    result, width = [], 0
    for character in value:
        size = text_width(character)
        if width + size > columns:
            break
        result.append(character)
        width += size
    return "".join(result)


def wrap_lines(value, columns, *, break_words=False, max_lines=None):
    """Wrap prose; controlled menu frames may also split long tokens."""
    columns = max(1, columns)
    lines = []
    for paragraph in terminal_text(value).expandtabs(4).splitlines() or [""]:
        remaining = paragraph.strip()
        if not remaining:
            lines.append("")
        while remaining:
            chunk = fit_text(remaining, columns)
            if len(chunk) == len(remaining):
                lines.append(remaining)
                break
            cut = chunk.rfind(" ")
            if cut <= 0:
                cut = max(1, len(chunk)) if break_words else remaining.find(" ", len(chunk))
                if cut < 0:
                    cut = len(remaining)
            lines.append(remaining[:cut].rstrip())
            remaining = remaining[cut:].lstrip()
            if max_lines and len(lines) >= max_lines:
                suffix = "." * min(3, columns)
                lines[-1] = fit_text(lines[-1], columns - len(suffix)) + suffix
                return lines
    return lines


def note(text, indent=2):
    columns = shutil.get_terminal_size().columns
    for line in wrap_lines(text, columns - indent):
        print(" " * indent + line)


def detail(label, value):
    label = terminal_text(label).replace("\n", " ")
    value = terminal_text(value).replace("\n", "\\n").replace("\t", "\\t")
    if text_width(label + ": " + value) + 2 < shutil.get_terminal_size().columns:
        print("  " + styled(label + ":") + " " + value)
    else:
        print("  " + styled(label + ":"))
        # Let the terminal soft-wrap literal paths/URLs so copied values stay intact.
        print("    " + value)


def ask_text(label, default=None, *, ask=input):
    prompt = terminal_text(f"{label} [{default}]: " if default is not None else f"{label}: ")
    print()
    print(styled(label))
    if default is not None:
        detail("Default", default if str(default) else "(empty)")
    return ask("  > " if ask is input else prompt)
