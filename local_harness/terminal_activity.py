"""Short action labels from known native fields, without dumping tool arguments."""
from urllib.parse import urlsplit

from .terminal_text import terminal_text
from .terminal_ui import fit_text, text_width


def _short(value, width=120):
    if not isinstance(value, str):
        return ''
    value = ' '.join(terminal_text(value).split())
    return fit_text(value, width - 1) + '…' if text_width(value) > width else value


def _url(value):
    if not isinstance(value, str):
        return ''
    try:
        url = urlsplit(value)
        return _short(url.hostname + url.path) if url.scheme in ('http', 'https') and url.hostname else ''
    except ValueError:
        return ''


def tool_summary(name, arguments=None):
    args = arguments if isinstance(arguments, dict) else {}
    label, context = 'Using ' + _short(name, 60), ''
    if name == 'web_search':
        label = 'Searching the web'
        queries = args.get('queries', [])
        if isinstance(queries, list):
            context = '; '.join(_short(query, 90) for query in queries[:2] if isinstance(query, str))
    elif name == 'web_fetch':
        label, context = 'Reading page', _url(args.get('url'))
    elif name == 'update_research_plan':
        label = 'Updating research plan'
    elif name in ('read', 'write', 'edit'):
        label = {'read': 'Reading file', 'write': 'Writing file', 'edit': 'Editing file'}[name]
        context = _short(args.get('file_path'))
    elif name == 'bash':
        label, context = 'Running command', _short(args.get('description'))
    elif name in ('grep', 'glob'):
        label, context = 'Finding files' if name == 'glob' else 'Searching files', _short(args.get('pattern'))
    elif name in ('search_tools', 'load_tools'):
        label = 'Finding tools' if name == 'search_tools' else 'Loading tools'
        groups = args.get('groups')
        context = _short(args.get('query')) if name == 'search_tools' else (
            ', '.join(_short(group, 30) for group in groups[:4]) if isinstance(groups, list) else '')
    elif name == 'browser':
        label = 'Browser: ' + (_short(args.get('action'), 30) or 'working')
        context = _url(args.get('url'))
    return label + (': ' + context if context else '')
