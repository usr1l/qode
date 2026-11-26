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
console.log('Blinded generation, matched budgets, rolling checkpoints, bounded lookup, cache receipts and grading passed.');
