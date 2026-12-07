"""Checked standard-library import repair keeps the original submission and grade."""
import hashlib
from pathlib import Path
import tempfile
import unittest

from benchmarks.programming.counterexamples import check_contract_case
from benchmarks.programming.repair_prompts import repair_prompt
from benchmarks.programming.standard_imports import _insert_import


CASE = {'number':'synthetic', 'method':'first', 'statement':'Return the first number.',
        'checks':[([[2,9]],2),([[-1]],-1)]}


class StandardImportTests(unittest.TestCase):
    def test_chained_annotation_and_runtime_imports_pass_without_editing_submission(self):
        original = '"""Learner module."""\nclass Solution:\n def first(self, xs: List[int]):\n  return deque(xs)[0]\n'
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'solution.py'
            path.write_text(original)
            checked = check_contract_case(path, CASE)
            if checked['status']=='unavailable':self.skipTest('Isolated Python unavailable')
            self.assertEqual(checked['status'],'failed')
            fixed = checked['standard_import_repair']
            self.assertEqual(fixed['imports'],['from typing import List','from collections import deque'])
            self.assertEqual((fixed['status'],fixed['tests_run'],fixed['receipt_valid']),('passed',2,True))
            self.assertEqual(path.read_text(),original)
            self.assertTrue(fixed['source'].startswith('"""Learner module."""'))
            self.assertEqual(hashlib.sha256(fixed['source'].encode()).hexdigest(),fixed['candidate_sha256'])
            self.assertIsNone(repair_prompt(CASE,path,checked))
            path.write_text(fixed['source'])
            rerun = check_contract_case(path,CASE)
            self.assertEqual((rerun['status'],rerun['candidate_sha256']),('passed',fixed['candidate_sha256']))

    def test_logic_failure_stays_failed_and_unknown_names_are_left_to_the_author(self):
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'solution.py'
            path.write_text('class Solution:\n def first(self, xs: List[int]): return 99\n')
            result=check_contract_case(path,CASE)
            if result['status']=='unavailable':self.skipTest('Isolated Python unavailable')
            self.assertEqual(result['standard_import_repair']['status'],'failed')
            self.assertNotIn('source',result['standard_import_repair'])
            for name in ('missing_input','bisect'):
                path.write_text(f'class Solution:\n def first(self,xs): return {name}(xs)\n')
                result=check_contract_case(path,CASE)
                self.assertNotIn('standard_import_repair',result)

    def test_encoding_cookie_docstring_and_future_import_keep_their_positions(self):
        original=('#!/usr/bin/python3\r\n# coding: latin-1\r\n"""café"""\r\n'
                  'from __future__ import annotations\r\nvalue = deque()\r\n').encode('latin-1')
        fixed=_insert_import(original,'from collections import deque')
        self.assertEqual(fixed,original.replace(b'value =',b'from collections import deque\r\nvalue ='))
        compile(fixed,'solution.py','exec')
