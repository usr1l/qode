"""Keyboard choices for setup, with numbered prompts for plain input streams."""

import os
import select
import shutil
import signal
import sys
import threading

from .terminal_text import terminal_text
from .terminal_ui import fit_text as _fit, styled, text_width, wrap_lines


class ChoiceCancelled(KeyboardInterrupt):
    """Escape cancels a menu without implying a task interruption."""


class ChoiceWithdrawn(Exception):
    """The owner withdrew a pending menu before the user answered."""


def _check_cancelled(cancelled):
    if cancelled is not None and cancelled.is_set():
        raise ChoiceWithdrawn()


def _plain(value):
    return terminal_text(value).replace("\n", " ").replace("\t", " ")


def _key(descriptor, cancelled=None):
    if cancelled is not None:
        while True:
            _check_cancelled(cancelled)
            if select.select([descriptor], [], [], .1)[0]:
                break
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
            raise ChoiceCancelled()
    return value


def _terminal_choice(title, options, index, groups, cancelled=None):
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
        if cancelled is None and threading.current_thread() is threading.main_thread():
            previous_terminate = signal.signal(signal.SIGTERM, terminate)
        tty.setcbreak(descriptor, termios.TCSANOW)
        output.write("\x1b[?25l")
        while True:
            size = shutil.get_terminal_size()
            lines, count = _menu_lines(title, options, index, groups, size.columns, size.lines)
            clear()
            for line, role in lines:
                text = _fit(line, max(1, size.columns - 1))
                output.write((styled(text, role) if role else text) + "\n")
            output.flush()
            rows = len(lines)
            key = _key(descriptor, cancelled)
            _check_cancelled(cancelled)
            if count == 0:
                continue  # Resize before accepting a choice the user cannot see.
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
            try:
                if cancelled is not None and cancelled.is_set():
                    termios.tcflush(descriptor, termios.TCIFLUSH)
            finally:
                termios.tcsetattr(descriptor, termios.TCSANOW, attributes)
        finally:
            if previous_terminate is not None:
                signal.signal(signal.SIGTERM, previous_terminate)
            clear()
            output.write("\x1b[?25h")
            output.flush()


def _menu_lines(title, options, index, groups, columns, height):
    """Reserve actual visible rows for groups, wrapped options, and all controls."""
    width = max(1, columns - 1)
    if columns < 20 or height < 8:
        budget = max(1, height - 1)
        if budget < 3:
            return [("Resize", "label"), ("Esc", None)][-budget:], 0
        resize = [(line, "label") for line in wrap_lines("Resize terminal; press a key", width, break_words=True)]
        cancel = [(line, None) for line in wrap_lines("Esc: cancel", width, break_words=True)]
        return (resize[:max(0, budget - len(cancel))] + cancel)[-budget:], 0
    footer = []
    for control in ("Up/Down: select", "Enter: confirm", f"Esc: cancel ({index + 1}/{len(options)})"):
        if footer and text_width(footer[-1][0] + "; " + control) <= width:
            footer[-1] = (footer[-1][0] + "; " + control, None)
        else:
            footer.extend((line, None) for line in wrap_lines(control, width, break_words=True))
    for count in range(min(10, len(options)), 0, -1):
        start = min(max(0, index - count + 1), len(options) - count)
        lines = [(_fit(title, width), "label")]
        previous_group = None
        for number in range(start, start + count):
            group = groups.get(options[number][0])
            if group and group != previous_group:
                if previous_group is not None:
                    lines.append(("", None))
                lines.extend(("  " + line, "label") for line in wrap_lines(group, width - 2, break_words=True))
            previous_group = group
            for offset, line in enumerate(wrap_lines(options[number][1], max(1, width - 2),
                                                     break_words=True, max_lines=3)):
                prefix = "> " if number == index and offset == 0 else "  "
                lines.append((prefix + line, "selected" if number == index else None))
        if len(lines) + len(footer) + 1 <= max(1, height - 1):
            return lines + [("", None)] + footer, count
        if len(lines) + len(footer) <= max(1, height - 1):
            return lines + footer, count
    # Keep the choice and Enter/Esc visible in short windows before extra spacing.
    heading = [(_fit(title, width), "label")]
    if groups.get(options[index][0]):
        heading.extend(("  " + line, "label") for line in wrap_lines(groups[options[index][0]], width - 2, break_words=True))
    available = height - len(footer) - len(heading) - 1
    if available < 1:
        return [("Enlarge terminal", "label"), ("Esc: cancel", None)], 0
    selected = [(line, role) for line, role in lines if role == "selected"]
    return heading + selected[:available] + footer, 1


def select_option(title, options, default=None, *, ask=input, aliases=None, groups=None, cancelled=None):
    """Return the chosen value only after confirmation; never infer approval."""
    options = [(value, _plain(label)) for value, label in options]
    if not options:
        raise ValueError("A selection needs at least one option")
    title = _plain(title)
    groups = {value: _plain(label) for value, label in (groups or {}).items()}
    index = next((i for i, (value, _) in enumerate(options) if value == default), 0)
    _check_cancelled(cancelled)
    print()
    if ask is input and sys.stdin.isatty() and sys.stdout.isatty() and os.environ.get("TERM") != "dumb":
        value, label = _terminal_choice(title, options, index, groups, cancelled)
        print(styled(f"{title}: {label}") + "\n")
        return value
    print(styled(title))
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
    prompt = f"Selection [{index + 1}]: "
    if cancelled is not None and ask is input:
        # Dumb terminals keep numbered input, but a withdrawn request cannot hang.
        print(prompt, end='', flush=True)
        try:
            while True:
                _check_cancelled(cancelled)
                if select.select([sys.stdin], [], [], .1)[0]:
                    reply = sys.stdin.readline()
                    if not reply:
                        raise EOFError()
                    break
        except ChoiceWithdrawn:
            if sys.stdin.isatty():
                import termios
                termios.tcflush(sys.stdin.fileno(), termios.TCIFLUSH)
            raise
        reply = reply.strip()
    else:
        reply = ask(prompt).strip()
    _check_cancelled(cancelled)
    if reply == '\x1b':
        raise ChoiceCancelled()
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
