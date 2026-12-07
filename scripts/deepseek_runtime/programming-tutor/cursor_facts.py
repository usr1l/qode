"""Describe branch outcomes at a Python snippet's cursor without running the snippet."""
import ast
import json
import sys
import textwrap


def _branch_facts(test, truth):
    if isinstance(test, ast.UnaryOp) and isinstance(test.op, ast.Not):
        return _branch_facts(test.operand, not truth)
    if isinstance(test, ast.BoolOp) and isinstance(test.op, ast.And if truth else ast.Or):
        return [fact for value in test.values for fact in _branch_facts(value, truth)]
    expression = ast.unparse(test)
    if len(expression) > 160:
        return []
    if isinstance(test, ast.Compare) and len(test.ops) == 1 and isinstance(test.ops[0], (ast.In, ast.NotIn)):
        present = truth == isinstance(test.ops[0], ast.In)
        relationship = "was in" if present else "was outside"
        return [f"{ast.unparse(test.left)} {relationship} {ast.unparse(test.comparators[0])}"]
    return [f"{expression} evaluated as {'true' if truth else 'false'}"]


def _loop_membership_note(scope, ancestors, guard):
    """Identify a fresh collection used only by a loop's membership guard."""
    test = guard.test
    if not (isinstance(test, ast.Compare) and len(test.ops) == 1 and isinstance(test.ops[0], ast.In)
            and isinstance(test.left, ast.Name) and isinstance(test.comparators[0], ast.Name)):
        return None
    item, collection = test.left, test.comparators[0]
    loop = next((node for node in reversed(ancestors) if isinstance(node, ast.For)), None)
    if not (loop and isinstance(loop.target, ast.Name) and loop.target.id == item.id):
        return None
    references = [node for node in ast.walk(scope) if isinstance(node, ast.Name) and node.id == collection.id]
    if len(references) != 2:
        return None
    for stmt in scope.body:
        if not (isinstance(stmt, ast.Assign) and len(stmt.targets) == 1 and stmt.targets[0] in references
                and stmt.lineno < loop.lineno):
            continue
        value = stmt.value
        empty = ((isinstance(value, ast.Dict) and not value.keys) or (isinstance(value, ast.List) and not value.elts)
                 or (isinstance(value, ast.Call) and isinstance(value.func, ast.Name)
                     and value.func.id in ('set', 'list', 'dict') and not value.args and not value.keywords))
        if empty:
            return (f'Try two identical items in succession. {collection.id} starts as {ast.unparse(value)}. '
                    f'Its only other use in the prefix tests membership. If the first iteration simply advances, '
                    f'the second membership test gives the same result. Focus the hint on the missing change to '
                    f'{collection.id} that lets the next iteration recognize the earlier {item.id}.')
    return None


def _mapping_example(ancestors, facts, scope):
    """Use a literal membership example, treating its current value as hypothetical."""
    for stmt in reversed(scope.body):
        if not (isinstance(stmt, ast.Assign) and len(stmt.targets) == 1 and isinstance(stmt.targets[0], ast.Name)
                and isinstance(stmt.value, ast.Dict) and stmt.lineno < ancestors[-1].lineno):
            continue
        name = stmt.targets[0].id
        lookup = next((f.removesuffix(f' was in {name}') for f in facts if f.endswith(f' was in {name}')), '')
        if not lookup.isidentifier():
            continue
        pairs = list(zip(stmt.value.keys, stmt.value.values))
        if not pairs or not all(isinstance(n, ast.Constant) and type(n.value) in (str, int) for pair in pairs for n in pair):
            continue
        mapping = {k.value: v.value for k, v in pairs}
        key, value = next(iter(mapping.items()))
        if len(repr(key)) + len(repr(value)) <= 60:
            access = f'{name}[{lookup}]'
            example = (f'For example, if {lookup} is {key!r} and {name} has the displayed literal entries, '
                       f'{access} is {value!r}.')
            for node in reversed(ancestors):
                if not isinstance(node, ast.If):
                    continue
                for comp in ast.walk(node.test):
                    if not isinstance(comp, ast.Compare) or len(comp.ops) != 1:
                        continue
                    operands = [ast.unparse(comp.left), ast.unparse(comp.comparators[0])]
                    if access not in operands or operands[0] == operands[1]:
                        continue
                    truth = {ast.Eq: 'true', ast.NotEq: 'false'}.get(type(comp.ops[0]))
                    if truth and f'{ast.unparse(comp)} evaluated as {truth}' in facts:
                        other = operands[1 - operands.index(access)]
                        return example + f' A matching example has {other} already equal to {value!r} before the next line.'
            return example
    return None


def cursor_facts(source):
    """Handle a just-opened branch or a direct, conditional exit at the end."""
    if not isinstance(source, str) or len(source) > 12000:
        return []
    source = textwrap.dedent(source).rstrip()
    if not source:
        return []
    last = source.splitlines()[-1]
    opened = last.rstrip().endswith(':')
    if opened:
        indent = last[:len(last) - len(last.lstrip())]
        source += '\n' + indent + ('\t' if '\t' in indent else '    ') + 'pass'
    try:
        tree = ast.parse(source)
        end = len(source.splitlines())
        ancestors = []
        parent = tree
        while True:
            child = next((node for node in ast.iter_child_nodes(parent) if isinstance(node, ast.stmt)
                          and node.lineno <= end <= node.end_lineno), None)
            if child is None:
                break
            ancestors.append(child)
            parent = child
        if len(ancestors) < 2:
            return []
        if not opened:
            guard, exit_node = ancestors[-2:]
            if not (isinstance(guard, ast.If) and not guard.orelse and guard.body == [exit_node]
                    and isinstance(exit_node, (ast.Return, ast.Raise, ast.Break, ast.Continue))):
                return []
        facts = []
        for parent, child in zip(ancestors, ancestors[1:]):
            # A nested definition has its own execution time and branch conditions.
            if isinstance(parent, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                facts = []
            if isinstance(parent, ast.If):
                in_body = child in parent.body
                if not opened and parent is guard:
                    in_body = False
                facts.extend(_branch_facts(parent.test, in_body))
            elif isinstance(parent, ast.While) and child in parent.body:
                facts.extend(_branch_facts(parent.test, True))
        facts = facts[-8:]
        scope = next((n for n in reversed(ancestors) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))), tree)
        if not opened:
            membership = _loop_membership_note(scope, ancestors, guard)
            if membership:
                facts.append(membership)
        example = _mapping_example(ancestors, facts, scope)
        return [*facts, example] if example else facts
    except (SyntaxError, ValueError, RecursionError):
        return []


if __name__ == '__main__':
    print(json.dumps(cursor_facts(sys.stdin.read(12001))))
