import assert from 'node:assert/strict';
import {assertIdleBoundary} from '../scripts/deepseek_runtime/idle-boundary.mjs';
import {contextPolicy, contextSnapshot, observeContextOperation} from '../scripts/deepseek_runtime/thread-settings/lifecycle.mjs';

const settings = {context_tokens: 131072, effective_context_tokens: 131072,
  loaded_context_tokens: 262144, max_output_tokens: 2048};
assert.deepEqual(contextPolicy(settings), {messageBudget: 129024, headroom: 1024,
  threshold: 104857.6, retain: 20643, summaryMaximum: 2048});
for (const [context, output, expected] of [
  [262144, 4096, 4096], [32768, 384, 384], [8192, 4096, 1024], [4097, 4096, 1],
]) {
  const view = contextSnapshot({}, {...settings, effective_context_tokens: context, max_output_tokens: output});
  assert.equal(view.summary_max_tokens, expected);
}
const snapshot = contextSnapshot({totalTokens: 1200, surfaceTokens: 1100}, settings);
assert.equal(snapshot.measurement_basis, 'native-estimate');
assert.equal(snapshot.envelope_tokens, 100);
assert.equal(snapshot.trigger_tokens, 104857);
assert.match(snapshot.accounting, /unvalidated/);
assert.equal(contextSnapshot({}, settings).total_tokens, null);

let tokens = 1200, now = 10;
const agent = {session: {surface: {replaceGeneration: 0}, seq: 0}, status: 'idle',
  inbox: {nextTurn: [], nextStep: []}};
const events = [], remembered = [];
const options = {agent, trigger: 'manual', measure: () => ({totalTokens: tokens}),
  clock: () => now, notify: event => events.push(event), remember: event => remembered.push(event)};
assert.equal(await observeContextOperation({...options, operation: async () => {
  tokens = 700; now = 35; agent.session.surface.replaceGeneration++; return 'saved';
}}), 'saved');
assert.equal(events[0].phase, 'started');
assert.deepEqual(events[1], {phase: 'completed', trigger: 'manual', before_tokens: 1200,
  after_tokens: 700, duration_ms: 25, measurement_basis: 'native-estimate', durable_progress: true});
await assert.rejects(observeContextOperation({...options, operation: async () => {
  tokens = 600; agent.session.surface.replaceGeneration++; throw new Error('persistence interrupted');
}}), /persistence/);
assert.equal(remembered.at(-1).phase, 'failed');
assert.equal(remembered.at(-1).durable_progress, true);
const controller = new AbortController();
await assert.rejects(observeContextOperation({...options, signal: controller.signal, operation: async () => {
  controller.abort(); controller.signal.throwIfAborted();
}}), /abort/i);
assert.equal(remembered.at(-1).phase, 'cancelled');
await observeContextOperation({...options, measure: () => {throw Error('meter unavailable');},
  notify: () => {throw Error('observer unavailable');}, operation: async () => 'still settled'});

assertIdleBoundary(agent);
assert.throws(() => assertIdleBoundary({...agent, status: 'running'}), /idle/);
assert.throws(() => assertIdleBoundary({...agent, inbox: {nextTurn: [{}], nextStep: []}}), /queued/);
const pending = [{type: 'turn/start'}, {type: 'tool/call', data: {callId: 'pending'}}, {type: 'turn/end'}];
const withEvents = events => ({...agent, session: {seq: events.length, eventAt: i => events[i]}});
assert.throws(() => assertIdleBoundary(withEvents(pending)), /pending/);
assert.throws(() => assertIdleBoundary(withEvents([{type: 'turn/start'}])), /unfinished/);
assertIdleBoundary(withEvents([...pending.slice(0, 2),
  {type: 'tool/result', data: {message: {toolCallId: 'pending'}}}, pending[2]]));
console.log('Context lifecycle, summary budget and safe idle boundary checks passed.');
