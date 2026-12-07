"""Frozen exercise adapters; executed only inside the independent sandbox."""
import builtins
import copy
import math
import unittest
from collections import deque


class ListNode:
    def __init__(self, val=0, next=None):
        self.val, self.next = val, next


class TreeNode:
    def __init__(self, val=0, left=None, right=None):
        self.val, self.left, self.right = val, left, right


class Node:
    def __init__(self, val=0, next=None, random=None, neighbors=None):
        if isinstance(next, list):
            neighbors, next = next, None
        self.val, self.next, self.random = val, next, random
        self.neighbors = [] if neighbors is None else neighbors


def linked(values):
    dummy = tail = ListNode()
    for value in values:
        tail.next = ListNode(value)
        tail = tail.next
    return dummy.next


def nodes(head):
    seen, result = set(), []
    while head is not None:
        if id(head) in seen or len(result) > 10000:
            raise AssertionError('unexpected cycle or excessive linked-list size')
        seen.add(id(head)); result.append(head); head = head.next
    return result


def tree(values):
    if not values:
        return None
    root = TreeNode(values[0])
    queue, index = deque([root]), 1
    while queue and index < len(values):
        parent = queue.popleft()
        for field in ('left', 'right'):
            if index < len(values) and values[index] is not None:
                child = TreeNode(values[index]); setattr(parent, field, child); queue.append(child)
            index += 1
    return root


def flatten(root):
    queue, result, seen = deque([root]), [], set()
    while queue:
        node = queue.popleft()
        if node is None:
            result.append(None); continue
        if id(node) in seen or len(seen) > 10000:
            raise AssertionError('unexpected tree cycle or node sharing')
        seen.add(id(node)); result.append(node.val); queue.extend([node.left, node.right])
    while result and result[-1] is None:
        result.pop()
    return result


def immutable(value):
    if isinstance(value, (list, tuple)):
        return tuple(immutable(x) for x in value)
    return value


def compare(test, case, original, actual, expected):
    norm = case.get('norm')
    if norm == 'sort':
        test.assertEqual(sorted(immutable(x) for x in actual), sorted(immutable(x) for x in expected))
    elif norm == 'groups':
        test.assertEqual(sorted(tuple(sorted(x)) for x in actual), sorted(tuple(sorted(x)) for x in expected))
    elif norm == 'float':
        test.assertTrue(math.isclose(actual, expected, rel_tol=1e-9, abs_tol=1e-9), (actual, expected))
    elif norm == 'palindrome':
        test.assertIsInstance(actual, str)
        test.assertEqual(len(actual), expected)
        test.assertEqual(actual, actual[::-1])
        test.assertIn(actual, original[0])
    elif norm == 'topological':
        if not expected:
            test.assertEqual(actual, []); return
        n, edges = original
        test.assertEqual(sorted(actual), list(range(n)))
        position = {x:i for i,x in enumerate(actual)}
        test.assertTrue(all(position[b] < position[a] for a,b in edges))
    elif norm == 'alien':
        if not expected:
            test.assertEqual(actual, ''); return
        words = original[0]
        test.assertEqual(sorted(actual), sorted(set(''.join(words))))
        position = {x:i for i,x in enumerate(actual)}
        for a,b in zip(words, words[1:]):
            for x,y in zip(a,b):
                if x != y:
                    test.assertLess(position[x],position[y]); break
            else:
                test.assertLessEqual(len(a),len(b))
    else:
        test.assertEqual(immutable(actual), immutable(expected))


def exercise(test, module, case, raw_args, expected):
    args = copy.deepcopy(raw_args)
    mode, method = case.get('mode'), case['method']
    if mode == 'state':
        obj = getattr(module, method)(*args)
        for name, parameters, value in expected:
            test.assertEqual(getattr(obj, name)(*copy.deepcopy(parameters)), value, name)
        return
    if mode == 'string_codec':
        data = module.Codec().encode(args[0])
        test.assertIsInstance(data, str)
        test.assertEqual(module.Codec().decode(data), expected)
        return
    if mode == 'tree_codec':
        data = module.Codec().serialize(tree(args[0]))
        test.assertIsInstance(data, str)
        test.assertEqual(flatten(module.Codec().deserialize(data)), expected)
        return
    obj = module.Solution()
    function = getattr(obj, method)
    for index in case.get('list_args', []):
        args[index] = linked(args[index])
    for index in case.get('tree_args', []):
        args[index] = tree(args[index])
    if mode == 'list_many':
        args[0] = [linked(value) for value in args[0]]
    if mode == 'cycle':
        head = linked(args[0]); chain = nodes(head)
        if args[1] >= 0:
            chain[-1].next = chain[args[1]]
        test.assertIs(function(head), expected)
        return
    if mode == 'lca':
        root = tree(args[0]); found = {}; queue = [root]
        while queue:
            node = queue.pop()
            if node:
                found[node.val] = node; queue.extend([node.left,node.right])
        result = function(root, found[args[1]], found[args[2]])
        test.assertIs(result, found[expected]); return
    if mode == 'random_list':
        original = [Node(x[0]) for x in args[0]]
        for i,node in enumerate(original):
            node.next = original[i+1] if i+1 < len(original) else None
            node.random = original[args[0][i][1]] if args[0][i][1] is not None else None
        copied = nodes(function(original[0] if original else None))
        test.assertFalse(set(map(id,original)) & set(map(id,copied)))
        indices = {id(node):i for i,node in enumerate(copied)}
        result = [[n.val,indices[id(n.random)] if n.random is not None else None] for n in copied]
        test.assertEqual(result, expected); return
    if mode == 'graph':
        original = [Node(i+1) for i in range(len(args[0]))]
        for i,node in enumerate(original):
            node.neighbors = [original[j-1] for j in args[0][i]]
        root = function(original[0] if original else None)
        if not original:
            test.assertIsNone(root); return
        queue, copied = [root], {}
        while queue:
            node = queue.pop()
            if node.val in copied:
                test.assertIs(copied[node.val], node); continue
            test.assertNotIn(id(node),set(map(id,original)))
            test.assertLess(len(copied),len(original))
            copied[node.val] = node; queue.extend(node.neighbors)
        test.assertEqual(sorted(copied),list(range(1,len(original)+1)))
        result = [sorted(n.val for n in copied[i+1].neighbors) for i in range(len(original))]
        test.assertEqual(result, [sorted(row) for row in expected]); return
    original_nodes = nodes(args[0]) if case['number'] == '25' else []
    original_values = {id(n):n.val for n in original_nodes}
    actual = function(*args)
    if mode in ('mutate', 'list_mutate'):
        test.assertIsNone(actual)
        actual = args[0]
    if mode in ('list', 'list_mutate', 'list_many'):
        chain = nodes(actual)
        if original_nodes:
            test.assertEqual({id(n):n.val for n in chain}, original_values)
        actual = [n.val for n in chain]
    if mode == 'tree_result':
        actual = flatten(actual)
    if case.get('preserve'):
        test.assertEqual(args, raw_args, 'input must not be modified')
    compare(test, case, raw_args, actual, expected)


def install_tests(case):
    # Judge-provided node types mirror online-judge calling conventions. Imports
    # for all other symbols remain the candidate's responsibility.
    builtins.ListNode, builtins.TreeNode, builtins.Node = ListNode, TreeNode, Node
    import solution
    methods = {}
    for index,(args,expected) in enumerate(case['checks']):
        def check(self, args=args, expected=expected):
            exercise(self, solution, case, args, expected)
        methods[f'test_contract_{index:03d}'] = check
    return type('ContractChecks', (unittest.TestCase,), methods)
