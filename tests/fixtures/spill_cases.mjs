// Synthetic large results for retention tests. These contain no real user data.
export function spillCases() {
  const make = (position, kind) => {
    const lines = Array.from({length: 600}, (_, index) =>
      `record ${String(index + 1).padStart(4, '0')}: routine inspection complete; no exception reported.`);
    const at = {start: 2, middle: 298, end: 596}[position];
    const evidence = kind === 'error'
      ? 'FAILED tests/test_revision.py::test_revision: expected revision 17; observed revision 16.'
      : kind === 'citation'
        ? 'Source: ledger.txt:42. Correction: release code is CEDAR, replacing BIRCH.'
        : 'The approved count is 31; the earlier value 29 is obsolete.';
    lines[at] = evidence;
    return {id: kind + '-' + position, kind, position, text: lines.join('\n'), evidence};
  };
  const cases = ['start', 'middle', 'end'].flatMap(position =>
    ['error', 'citation', 'fact'].map(kind => make(position, kind)));
  const combined = cases[0].text.split('\n');
  const critical = [cases[0].evidence, cases[4].evidence, cases[8].evidence];
  for (const [index, at] of [2, 298, 596].entries()) combined[at] = critical[index];
  cases.push({id: 'combined', kind: 'combined', position: 'all', text: combined.join('\n'), evidence: critical});
  return cases;
}
