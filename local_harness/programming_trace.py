"""Bounded line observations inside the isolated programming checker."""
from collections import Counter, OrderedDict
from itertools import islice
from dis import opname
from inspect import CO_NEWLOCALS
import json
import sys


def display(value, depth=0):
    """Render small, standard Python values without calling user-defined repr."""
    kind = type(value)
    if value is None or kind in (bool, float):
        return repr(value)
    if kind is int:
        return str(value) if value.bit_length() <= 128 else '<large int>'
    if kind is str:
        return repr(value[:28]) + ('...' if len(value) > 28 else '')
    if depth >= 2:
        return '<nested value>'
    if kind in (list, tuple):
        items = [display(v, depth + 1) for v in value[:4]]
        if len(value) > 4:
            items.append('...')
        left, right = ('[', ']') if kind is list else ('(', ')')
        if kind is tuple and len(value) == 1:
            items[0] += ','
        return (left + ', '.join(items) + right)[:120]
    if kind in (dict, Counter, OrderedDict):
        items = [display(k, depth + 1) + ': ' + display(v, depth + 1)
                 for k, v in islice(value.items(), 4)]
        if len(value) > 4:
            items.append('...')
        return ('{' + ', '.join(items) + '}')[:120]
    return '<object>'


class LineTrace:
    def __init__(self, variables, limit):
        self.variables = variables
        self.limit = limit
        self.events = []
        self.truncated = False
        self.recorded_bytes = 0

    def observe(self, frame, event, arg):
        if frame.f_code.co_filename != '/workspace/solution.py' or not frame.f_code.co_flags & CO_NEWLOCALS:
            return None
        if event in ('line', 'return') and len(self.events) >= self.limit:
            self.truncated = True
            sys.settrace(None)
            return None
        elif event in ('line', 'return'):
            row = {'when': 'before_line' if event == 'line' else 'return',
                   'line': frame.f_lineno, 'function': frame.f_code.co_name}
            local = frame.f_locals
            row['locals'] = {name: display(local[name]) for name in self.variables if name in local}
            if event == 'return':
                # Python also emits 'return' while a frame unwinds or a generator suspends.
                op = opname[frame.f_code.co_code[frame.f_lasti]] if frame.f_lasti >= 0 else ''
                if op.startswith('YIELD'):
                    row['when'] = 'suspend'
                    row['value'] = display(arg)
                elif op.startswith('RETURN_'):
                    row['value'] = display(arg)
                else:
                    row['when'] = 'exception_exit'
            cost = len(json.dumps(row))
            if self.recorded_bytes + cost > 24000:
                self.truncated = True
                sys.settrace(None)
                return None
            self.recorded_bytes += cost
            self.events.append(row)
        return self.observe

    def report(self):
        return {'events': self.events, 'truncated': self.truncated,
                'basis': 'Locals immediately before executing a line or at a function return. Bounded display values.'}
