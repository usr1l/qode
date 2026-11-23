import assert from 'node:assert/strict';
import {assertIdleBoundary} from '../scripts/deepseek_runtime/idle-boundary.mjs';
import {contextPolicy, contextSnapshot, observeContextOperation} from '../scripts/deepseek_runtime/thread-settings/lifecycle.mjs';
import {trackActiveResearch} from '../scripts/deepseek_runtime/thread-settings/active-research.mjs';
import {isLongResearchRequest, isResearchContinuation} from '../scripts/deepseek_runtime/research-plan/scope.mjs';

assert(isLongResearchRequest('Research the history of each site and verify the sources.'));
assert(!isLongResearchRequest('Get last night’s NBA scores.'));
assert(isLongResearchRequest('Assemble migration dates for each region. Cite the original field reports for each date.'));
assert(!isLongResearchRequest('Give each ingredient and cite the original recipe.'));
assert(!isLongResearchRequest('List each ingredient. Do not cite any sources.'));
assert(!isLongResearchRequest('Reformat each of these source files and cite the accompanying reports.'));
assert(!isLongResearchRequest('Fix the typo in this title.\n\n> Cite the original reports for each region.'));
assert(!isLongResearchRequest('Read all source files in this workspace.'));
assert(!isLongResearchRequest('Read notes.txt and correct its spelling.\n\nThe research summarized all participants.'));
assert(!isLongResearchRequest('What are all sources of revenue in this sentence?'));
assert(!isLongResearchRequest('Add https://example.test/a https://example.test/b https://example.test/c to the readme.'));
assert(isResearchContinuation('Please resume the same investigation where we left off.'));
assert(!isResearchContinuation('Finish the analysis of this unrelated PDF.'));

const settings = {context_tokens: 131072, effective_context_tokens: 131072,
  loaded_context_tokens: 262144, max_output_tokens: 2048};
assert.deepEqual(contextPolicy(settings), {messageBudget: 129024, headroom: 1024,
  threshold: 104857.6, retain: 20643, summaryMaximum: 2048});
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

let onSessionEvent, nextSeq = 12;
const restored = [];
const session = {header: {origin: 'user'}, surface: {nodes: []}, append(type, data, intent) {
  const seq = nextSeq++;
  restored.push({type, data, intent, seq});
  this.surface.nodes.push(seq);
  return {seq};
}};
const restore = trackActiveResearch({on(name, handle) {
  assert.equal(name, 'session/event'); onSessionEvent = handle;
}}, message => message);
const sourceText = 'Read https://example.test/start and https://example.test/ExactCase?x=2.';
const emit = (type, data, extra) => onSessionEvent(session, {type, data, ...extra});
const emitUser = (seq, text) => emit('user/message', {source: {kind: 'user'}, content: [{type: 'text', text}]},
  {seq, surfaceOp: 'append'});
const meter = {measure: () => ({totalTokens: 100}), estimateMessage: () => 20};
emit('turn/start', {turn: 7});
emitUser(5, sourceText);
restore(session, 7, meter, 200);
assert.equal(restored.length, 0);
emit('tool/call', {name: 'web_fetch'});
session.surface.nodes.push(5);
restore(session, 7, meter, 200);
session.surface.nodes = [];
restore(session, 7, meter, 120);
restore(session, 8, meter, 200);
assert.equal(restored.length, 0);
restore(session, 7, meter, 200);
restore(session, 7, meter, 200);
assert.equal(restored.length, 1);
assert.deepEqual(restored[0].intent, {surfaceOp: 'append', sourceEventSeqs: [5]});
assert(restored[0].data.content[0].text.endsWith(sourceText));
assert.equal(restored[0].data.source.kind, 'qode-active-research-request');
session.surface.nodes = [];
restore(session, 7, meter, 200);
assert.equal(restored.length, 2);
emitUser(6, 'Switch the research topic.');
session.surface.nodes = [];
restore(session, 7, meter, 200);
emit('turn/end', {turn: 7});
emit('turn/start', {turn: 8});
emit('tool/call', {name: 'web_fetch'});
restore(session, 8, meter, 200);
assert.equal(restored.length, 2);
console.log('Context lifecycle, unchanged policy and safe idle boundary checks passed.');
