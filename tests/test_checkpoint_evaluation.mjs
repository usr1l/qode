import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {compareCases, fixturePath, score} from './measure_checkpoint_retention.mjs';

const cases = JSON.parse(readFileSync(fixturePath));
const allQuestions = cases.flatMap(f => f.probes.flat().map(p => p.q));
const baselineInstruction = 'Fixture baseline compact instruction.';
const requests = [], rows = [];
const narrative = 'Retain the task.';
const limits = {checkpoint: 256, answer: 128, window: 16384};
async function generate(messages, maximum, tools) {
  const last = messages.at(-1);
  requests.push({messages, maximum, tools});
  if (last.content.includes('Original message directory') || last.content === baselineInstruction) {
    for (const q of allQuestions) assert.ok(!JSON.stringify(messages).includes(q));
    assert.equal(tools, undefined);
    return {text: narrative, usage: {}, finish: 'stop'};
  }
  if (tools && last.role === 'user' && last.content.includes('msg:4')) {
    assert.equal(tools[0].function.name, 'checkpoint_read');
    return {finish: 'tool_calls', calls: [{id: 'verify', function: {name: 'checkpoint_read',
      arguments: '{"ref":"msg:4"}'}}]};
  }
  if (last.role === 'tool') {
    assert.match(last.content, /E_SHORT_BLOCK/);
    return {text: '{"retries":2}', usage: {prompt_tokens_details: {cached_tokens: 0}}, finish: 'stop'};
  }
  return {text: '{}', usage: null, finish: 'stop'};
}
const estimate = message => Math.max(1, Math.ceil(JSON.stringify(message.content).length / 4));
await compareCases(cases, {baselineInstruction, estimate, limits, repeats: 2, generate, record: r => rows.push(r)});
const checkpoints = rows.filter(r => r.phase === 'compact');
assert.equal(checkpoints.length, 24);
assert.ok(checkpoints.every(r => !r.error && r.checkpoint_estimate <= limits.checkpoint));
for (let i = 0; i < checkpoints.length; i += 2) {
  assert.equal(checkpoints[i].original_chunk_sha256, checkpoints[i + 1].original_chunk_sha256);
  assert.equal(checkpoints[i].max_tokens, checkpoints[i + 1].max_tokens);
  if (checkpoints[i].round === 1) assert.equal(checkpoints[i].visible_prefix_sha256, checkpoints[i + 1].visible_prefix_sha256);
}
const answers = rows.filter(r => r.phase === 'answer');
assert.equal(answers.length, 16 * 2 * 2 * 2);
assert.ok(answers.every(r => r.mode !== 'checkpoint-only' || (r.auto_lookups === 0 && r.tool_calls === 0)));
assert.ok(answers.some(r => r.grade.exact && r.tool_calls === 1 && r.provider_calls === 2 && r.hit_seqs.includes(4)));
assert.ok(answers.some(r => r.grade.exact && r.requests[1].cache === 'zero-cached-tokens'));
assert.ok(answers.some(r => r.cache === 'unreported'));
assert.ok(requests.some(r => r.messages.at(-1).content.includes('read {"file_path":"buoy-v1.tsv"}')));
assert.ok(!requests.some(r => JSON.stringify(r.messages).includes('{"retries":2}')));
const pairs = answers.filter(r => r.repeat === 0);
assert.ok(pairs.every(r => answers.some(s => s.repeat === 1 && s.prompt_sha256 === r.prompt_sha256)));

const quoted = [];
const first = 'clock UTC 19:41:08, elapsed since activation 00:14:08.';
await compareCases([cases[0]], {baselineInstruction, estimate, limits, record:r => quoted.push(r),
  generate: async messages => {
    const last = messages.at(-1).content;
    const proposal = last.includes('msg:4 tool') ? '\nEVIDENCE msg:4 ' + JSON.stringify(first) : '';
    return {text:narrative + proposal, finish:'stop'};
  }});
const candidateCheckpoints = quoted.filter(r => r.phase === 'compact' && r.arm === 'candidate');
assert.equal(candidateCheckpoints.length, 3);
assert.ok(candidateCheckpoints.every(r => r.checkpoint.some(b => b.text.includes(first))));
assert.ok(quoted.some(r => r.phase === 'checkpoint-audit' && r.literal_anchors.some(a => a.present)));

const masked = [];
await compareCases([cases[0]], {baselineInstruction, estimate, limits, candidateMasking:true,
  generate: async () => ({text:narrative, finish:'stop'}), record: r => masked.push(r)});
assert.notEqual(masked[0].visible_prefix_sha256, masked[1].visible_prefix_sha256);

const abandoned = 'We abandoned the guestbook because its pages were missing.';
const ablationSuite = [{id:'ablation', rounds:[[ ['user',abandoned] ], [ ['user','Leave the box closed.'] ]],
  probes:[[],[ {q:'Why was the guestbook ruled out? Return JSON with reason.', expected:{reason:'missing pages'}} ]]}];
for (const comparison of ['masking', 'boundaries']) {
  const evidence = [];
  await compareCases(ablationSuite, {baselineInstruction, estimate, limits, comparison,
    observationFixtures:true, candidateMasking:true, record:r => evidence.push(r),
    generate:async messages => {
      const currentSource = messages.at(-1).content.includes('msg:1 user "We abandoned');
      const record = currentSource ? 'EVIDENCE msg:1 ' + JSON.stringify(abandoned) : 'EVIDENCE msg:1 "fabricated quote"';
      return {text:narrative + '\n' + record, finish:'stop'};
    }});
  const generations = evidence.filter(r => r.phase === 'compact');
  assert.equal(generations.length, 4);
  for (const round of [1, 2]) {
    const pair = generations.filter(r => r.round === round);
    assert.equal(pair[0].original_chunk_sha256, pair[1].original_chunk_sha256);
    assert.equal(pair[0].max_tokens, pair[1].max_tokens);
    const candidate = pair.find(r => r.arm === 'candidate');
    const control = pair.find(r => r !== candidate);
    assert.ok(candidate.masked_observations.some(o => o.replacement.includes('manifest check')));
    assert.ok(candidate.masked_observations.some(o => o.replacement.includes('rows recur unchanged')));
    if (round === 1) assert.ok(candidate.checkpoint.some(b => b.text.startsWith('Recorded task boundaries')));
    for (const frame of [candidate.checkpoint, control.checkpoint]) {
      const quotes = frame.find(b => b.text.startsWith('Source quotations'));
      // Only the first round supplies a valid proposal. The second must keep
      // its validated predecessor and reject a fabricated current proposal.
      const records = quotes.text.split('\n').slice(1).map(row => JSON.parse(row));
      assert.deepEqual(records, [{id:'msg:1', role:'user', quote:abandoned}]);
      assert.ok(!frame.some(b => b.text.includes('EVIDENCE msg:') || b.text.includes('fabricated quote')));
    }
    if (comparison === 'masking') {
      assert.equal(control.masked_observations.length, 0);
      assert.deepEqual(control.checkpoint, candidate.checkpoint);
    } else {
      assert.deepEqual(control.masked_observations, candidate.masked_observations);
      assert.ok(!control.checkpoint.some(b => b.text.startsWith('Recorded task boundaries')));
    }
  }
  for (const receipt of evidence.filter(r => r.phase === 'answer')) {
    assert.ok(receipt.requests.every(r => r.started_at_ms > 0 && r.ended_at_ms >= r.started_at_ms));
  }
}

const failed = [];
await compareCases([cases[0]], {baselineInstruction, estimate, limits, record: r => failed.push(r),
  generate: async () => ({text: 'x'.repeat(4096), finish: 'stop'})});
assert.equal(failed.filter(r => r.phase === 'answer').length, 0);
assert.equal(failed.filter(r => r.phase === 'compact' && r.error).length, 2);
assert.equal(failed.at(-1).omitted_probes_per_arm_and_mode, 4);
assert.equal(score('{"may_book":0}', {may_book:false}).exact, false);
assert.equal(score('{"new":"June 12","old":"June 19"}', {new:'June 19', old:'June 12'}).exact, false);
assert.equal(score('{"clock_utc":"00:14:08","elapsed":"19:41:08"}',
  {clock_utc:'19:41:08', elapsed:'00:14:08'}).exact, false);
const fenced = score('```json\n{"year":1993}\n```', {year:1993});
assert.equal(fenced.exact, false);
assert.equal(fenced.semantic.all_fields_correct, true);
assert.equal(score('```json\n{"year":1992,"year":1993}\n```',{year:1993}).semantic.all_fields_correct, false);
assert.equal(score('Possibly 1992.\n```json\n{"year":1993}\n```',{year:1993}).semantic.all_fields_correct, false);
console.log('Blinded generation, matched budgets, rolling checkpoints, bounded lookup, cache receipts and grading passed.');
