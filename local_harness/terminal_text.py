"""Display untrusted names and model output as plain terminal text."""


def terminal_text(value):
    return "".join(c for c in str(value) if c in "\n\t" or c.isprintable())
