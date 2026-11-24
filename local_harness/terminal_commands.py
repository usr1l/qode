"""Supported terminal commands, shared by discovery, help and input validation."""

from dataclasses import dataclass


@dataclass(frozen=True)
class TerminalCommand:
    name: str
    description: str
    argument: str = ''
    aliases: tuple[str, ...] = ()

    @property
    def usage(self):
        return self.name + (' ' + self.argument if self.argument else '')


COMMANDS = (
    TerminalCommand('/help', 'Commands and keyboard help'),
    TerminalCommand('/new', 'Start a new conversation'),
    TerminalCommand('/chats', 'Browse saved conversations'),
    TerminalCommand('/resume', 'Continue a terminal session', argument='ID'),
    TerminalCommand('/session', 'Current session ID'),
    TerminalCommand('/status', 'Workspace and model status'),
    TerminalCommand('/models', 'Choose a model'),
    TerminalCommand('/settings', 'Edit context, response settings and tools for this chat'),
    TerminalCommand('/effort', 'Choose the reasoning level for this chat'),
    TerminalCommand('/context', 'Inspect context estimates and compaction policy'),
    TerminalCommand('/compact', 'Compact older native history in this idle chat'),
    TerminalCommand('/tools', 'Inspect tool policy, discovery and last admitted tools'),
    TerminalCommand('/tools-reset', 'Reset discovered tool groups at an idle boundary'),
    TerminalCommand('/diagnostics', 'Show the latest turn measurements'),
    TerminalCommand('/export-diagnostics', 'Export the latest measurements explicitly', argument='FILE'),
    TerminalCommand('/model-settings', 'Edit model loading and new-chat defaults'),
    TerminalCommand('/permissions', 'Choose sandbox and approval permissions'),
    TerminalCommand('/browser', 'Open the dedicated Qode browser'),
    TerminalCommand('/exit', 'Exit Qode', aliases=('/quit',)),
)


def command_matches(text):
    """Only complete a command name, never an argument or multiline task."""
    if not text.startswith('/') or any(char.isspace() for char in text):
        return ()
    return tuple(command for command in COMMANDS
                 if any(name.startswith(text) for name in (command.name, *command.aliases)))


class UnknownCommand(ValueError):
    """A slash token outside the terminal command registry."""


def parse_command(text):
    parts = text.split(maxsplit=1)
    name = parts[0] if parts else ''
    argument = parts[1].strip() if len(parts) > 1 else ''
    command = next((command for command in COMMANDS
                    if name in (command.name, *command.aliases)), None)
    if command is None:
        raise UnknownCommand('Unknown command. Type /help for available commands.')
    if bool(argument) != bool(command.argument):
        raise ValueError('Usage: ' + command.usage)
    return command.name, argument


def command_help():
    return '\n'.join(f'{command.usage:<13} {command.description}' for command in COMMANDS)
