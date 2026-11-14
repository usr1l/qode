"""Present native tool visibility without treating it as execution permission."""

from .terminal_text import terminal_text


def format_tools(value):
    if (not isinstance(value, dict) or value.get('schema') != 'qode.tool-policy'
            or type(value.get('version')) is not int or value['version'] != 1):
        raise ValueError('Unsupported native tool snapshot')
    labels = {'auto': 'Auto', 'general': 'General (legacy)',
              'coding': 'Coding (legacy)', 'all': 'All tools'}
    policy = value.get('configured_policy')
    if policy not in labels or value.get('admitted_basis') not in (
            'last-native-request-header', 'no-request-yet'):
        raise ValueError('Invalid native tool policy')
    groups, tools = value.get('discovered_groups'), value.get('last_admitted_tools')
    for names in (groups, tools):
        if (not isinstance(names, list) or len(names) > 256
                or any(not isinstance(name, str) or not name or len(name) > 250 for name in names)):
            raise ValueError('Invalid native tool names')
    if type(value.get('reset_allowed')) is not bool:
        raise ValueError('Invalid native tool reset state')
    text = ('Saved tool policy: ' + labels[policy]
            + '\nDiscovered groups: ' + (', '.join(terminal_text(name) for name in groups) or 'none')
            + '\n' + ('No model request has admitted tools yet.' if value['admitted_basis'] == 'no-request-yet'
                       else f'Last model request admitted {len(tools)} tools: '
                       + ', '.join(terminal_text(name) for name in tools))
            + '\nTool visibility does not grant execution permission. Native approvals still apply.'
            + '\nReset: ' + ('available while idle' if value['reset_allowed'] else 'blocked until the native idle boundary'))
    return text
