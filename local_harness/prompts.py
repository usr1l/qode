"""Keyboard choices for setup, with numbered prompts for plain input streams."""

import os
import select
import shutil
import signal
import sys
import threading
import unicodedata

from .terminal_text import terminal_text
from .terminal_ui import styled


def _plain(value):
    return terminal_text(value).replace("\n", " ").replace("\t", " ")


def _fit(text, columns):
    result, width = [], 0
    for character in text:
        size = 0 if unicodedata.combining(character) else 2 if unicodedata.east_asian_width(character) in {"W", "F"} else 1
        if width + size > columns:
            break
        result.append(character)
        width += size
    return "".join(result)


def _key(descriptor):
    value = os.read(descriptor, 1)
    if not value or value == b"\x04":
        raise EOFError()
    if value == b"\x03":
        raise KeyboardInterrupt()
    if value == b"\x1b":
        # Accept fragmented CSI/SS3 arrows without waiting indefinitely for Esc.
        for _ in range(7):
            if not select.select([descriptor], [], [], .15)[0]:
                break
            value += os.read(descriptor, 1)
            if len(value) >= 3 and (65 <= value[-1] <= 90 or 97 <= value[-1] <= 122 or value[-1] == 126):
                break
        if value == b"\x1b":
            raise KeyboardInterrupt()
    return value


def _terminal_choice(title, options, index, groups):
    import termios
    import tty

    descriptor = sys.stdin.fileno()
    attributes = termios.tcgetattr(descriptor)
    output = sys.stdout
    rows = 0
    previous_terminate = None

    def terminate(signum, _frame):
        raise SystemExit(128 + signum)

    def clear():
        if rows:
            output.write(f"\x1b[{rows}A\r\x1b[J")

    try:
        if threading.current_thread() is threading.main_thread():
            previous_terminate = signal.signal(signal.SIGTERM, terminate)
        tty.setcbreak(descriptor, termios.TCSANOW)
        output.write("\x1b[?25l")
        while True:
            size = shutil.get_terminal_size()
            count = min(len(options), max(1, min(10, size.lines - 6 - 2 * len(set(groups.values())))))
            start = min(max(0, index - count + 1), len(options) - count)
            lines = [(title, "label"), ("", None)]
            previous_group = None
            for number in range(start, start + count):
                group = groups.get(options[number][0])
                if group and group != previous_group:
                    if previous_group is not None:
                        lines.append(("", None))
                    lines.append(("  " + group, "label"))
                previous_group = group
                lines.append((("> " if number == index else "  ") + options[number][1],
                              "selected" if number == index else None))
            lines.extend([("", None),
                          (f"Up/Down: select; Enter: confirm; Esc: cancel ({index + 1}/{len(options)})", "muted")])
            clear()
            for line, role in lines:
                text = _fit(line, max(1, size.columns - 1))
                output.write((styled(text, role) if role else text) + "\n")
            output.flush()
            rows = len(lines)
            key = _key(descriptor)
            if key in (b"\r", b"\n"):
                return options[index]
            if key in (b"\x1b[A", b"\x1bOA", b"k"):
                index = (index - 1) % len(options)
            elif key in (b"\x1b[B", b"\x1bOB", b"j"):
                index = (index + 1) % len(options)
            elif key in (b"\x1b[H", b"\x1bOH", b"\x1b[1~", b"\x1b[7~"):
                index = 0
            elif key in (b"\x1b[F", b"\x1bOF", b"\x1b[4~", b"\x1b[8~"):
                index = len(options) - 1
            elif key == b"\x1b[5~":
                index = max(0, index - count)
            elif key == b"\x1b[6~":
                index = min(len(options) - 1, index + count)
    finally:
        try:
            termios.tcsetattr(descriptor, termios.TCSANOW, attributes)
        finally:
            if previous_terminate is not None:
                signal.signal(signal.SIGTERM, previous_terminate)
            clear()
            output.write("\x1b[?25h")
            output.flush()


def select_option(title, options, default=None, *, ask=input, aliases=None, groups=None):
    """Return the chosen value only after confirmation; never infer approval."""
    options = [(value, _plain(label)) for value, label in options]
    if not options:
        raise ValueError("A selection needs at least one option")
    title = _plain(title)
    groups = {value: _plain(label) for value, label in (groups or {}).items()}
    index = next((i for i, (value, _) in enumerate(options) if value == default), 0)
    print()
    if ask is input and sys.stdin.isatty() and sys.stdout.isatty() and os.environ.get("TERM") != "dumb":
        value, label = _terminal_choice(title, options, index, groups)
        print(styled(f"{title}: {label}") + "\n")
        return value
    print(styled(title))
    print()
    previous_group = None
    for number, (value, label) in enumerate(options, 1):
        group = groups.get(value)
        if group and group != previous_group:
            if previous_group is not None:
                print()
            print(styled(group))
        previous_group = group
        print(f"  {number}. {label}")
    print()
    reply = ask(f"Selection [{index + 1}]: ").strip()
    if not reply:
        return options[index][0]
    if aliases and reply.casefold() in aliases:
        return aliases[reply.casefold()]
    if reply.isdecimal() and 1 <= int(reply) <= len(options):
        return options[int(reply) - 1][0]
    for value, label in options:
        if reply == str(value) or reply.casefold() == label.casefold():
            return value
    raise ValueError("Choose a displayed option number")


def confirm(title, *, ask=input):
    return select_option(title, [(False, "No"), (True, "Yes")], False, ask=ask,
                         aliases={"n": False, "no": False, "y": True, "yes": True})
