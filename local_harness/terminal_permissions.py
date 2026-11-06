"""Terminal presentation of native permission presets and action approvals."""

import json

from .terminal_text import terminal_text


LABELS = {'read-only': 'Read only', 'workspace-write': 'Workspace write',
          'danger-full-access': 'Full access'}
OUTCOMES = {'allowed-once', 'rejected', 'cancelled', 'unavailable'}
MAX_APPROVAL_DETAIL = 500_000


def choose_permission(view, state):
    """Choose a native preset without applying it or creating a conversation."""
    options = state.get('options', [])
    if not options:
        raise ValueError('DeepSeek did not provide any available permission presets.')
    choices = []
    current_label = LABELS.get(state.get('current'), state.get('current', 'Unknown'))
    for row in options:
        value = row['value']
        native_name = row.get('name', value)
        label = LABELS.get(value, value) if native_name == value else native_name
        suffix = ' (current)' if value == state.get('current') else ''
        if suffix:
            current_label = label
        description = row.get('description') or f"sandbox: {row['sandbox']}; approval: {row['approval']}"
        choices.append((value, terminal_text(label + suffix + '. ' + description)))
    scope = 'this conversation' if state.get('sessionId') else 'the next conversation'
    view.say(terminal_text('Permission mode for ' + scope + '.\nCurrent: ' + current_label +
                         f"\nSandbox: {state['sandbox']}; approval: {state['approval']}."))
    selected = view.choose('Permissions', choices, state.get('current'))
    if selected is None:
        return None
    if selected not in {value for value, _ in choices}:
        raise ValueError('Choose an available native permission preset.')
    if selected == 'danger-full-access' and selected != state.get('current'):
        view.say('Full access lets the agent change accessible files and run commands without '
                 'sandbox restrictions or approval prompts. Only enable it for tasks you trust.')
        if view.choose('Enable Full access?', [(False, 'Cancel'),
                       (True, 'I understand the risks; enable Full access')], False) is not True:
            return None
    return selected


def approval_details(request):
    """Display native request data literally, including the correlated tool arguments."""
    lines = ['Tool: ' + terminal_text(request.get('toolName', 'Unknown tool'))]
    for key, label in (('sessionId', 'Session'), ('callId', 'Call')):
        if request.get(key):
            lines.append(label + ': ' + terminal_text(request[key]))
    if request.get('reason'):
        lines.extend(['', 'Reason:', terminal_text(request['reason'])])
    if 'arguments' in request:
        arguments = request['arguments']
        if isinstance(arguments, str):
            try:
                formatted = json.dumps(json.loads(arguments), ensure_ascii=False, indent=2, allow_nan=False)
            except json.JSONDecodeError:
                formatted = arguments
        else:
            formatted = json.dumps(arguments, ensure_ascii=False, indent=2, allow_nan=False)
        lines.extend(['', 'Action arguments:', formatted])
    else:
        lines.extend(['', 'No tool arguments were supplied by the native runtime.'])
    return terminal_text('\n'.join(lines))


def request_approval(view, request, cancelled=None):
    """Return one native outcome; a withdrawn request can never grant access."""
    if cancelled is not None and cancelled.is_set():
        return 'cancelled'
    from .prompts import ChoiceCancelled, ChoiceWithdrawn, select_option
    try:
        details = approval_details(request)
    except (TypeError, ValueError, RecursionError):
        view.say('Approval unavailable: native action details could not be displayed.')
        return 'unavailable'
    if len(details) > MAX_APPROVAL_DETAIL:
        view.say('Approval unavailable: native action details exceed the terminal display limit.')
        return 'unavailable'
    if hasattr(view, 'approval'):
        outcome = view.approval(details, cancelled=cancelled)
    else:
        view.say('Approval requested\n' + details)
        try:
            if hasattr(view, 'ask'):
                outcome = select_option('Allow this action?', [('rejected', 'Reject'),
                                        ('allowed-once', 'Allow once')], 'rejected',
                                        ask=view.ask, cancelled=cancelled)
            else:
                outcome = view.choose('Allow this action?', [('rejected', 'Reject'),
                                      ('allowed-once', 'Allow once')], 'rejected')
        except ChoiceCancelled:
            outcome = 'rejected'
        except ChoiceWithdrawn:
            outcome = 'cancelled'
        except EOFError:
            outcome = 'unavailable'
    if cancelled is not None and cancelled.is_set():
        return 'cancelled'
    return outcome if isinstance(outcome, str) and outcome in OUTCOMES else 'rejected'
