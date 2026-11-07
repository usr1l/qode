import assert from 'node:assert/strict';
import {countLoadedWire} from '../scripts/model_service/token_count.mjs';
import {COMPACTED, EXCEEDED, createContextGuard} from '../scripts/deepseek_runtime/thread-settings/context.mjs';
import {projectCapturedWire, QWEN_TEMPLATE_SHA256} from '../scripts/model_service/token_projection.mjs';
const wire = {model: 'loaded', max_tokens: 512, messages: [{role: 'user', content: '精确计数'}], tools: []};
let identity = 'loaded', template = 'fixture-template', count = 173, changed, counts = 0;
const handle = {async getModelInfo() {return {identifier: identity, deviceIdentifier: null, modelKey: 'fixed'};},
  async getLoadConfig() {return {contextLength: 32768};},
  async getBasePredictionConfig() {return {promptTemplate: {jinjaPromptTemplate: {template}}};},
  async applyPromptTemplate(history, options) {assert.equal(history, wire.messages); assert.equal(options, wire.tools); return 'fixture';},
  async countTokens() {counts++; changed?.(); return count;}};
const client = {llm: {async listLoaded() {return [handle];}, model() {throw Error('No JIT lookup');}}};
const project = input => ({history: input.messages, options: input.tools});
const original = JSON.stringify(wire);
let result = await countLoadedWire(client, wire, undefined, project);
assert.equal(result.input_tokens, count); assert.equal(result.model, 'loaded'); assert.equal(JSON.stringify(wire), original);
assert.equal((await countLoadedWire(client, wire)).status, 'unsupported');
identity = 'changed'; await assert.rejects(countLoadedWire(client, wire, undefined, project), /changed/);
identity = 'loaded'; changed = () => template = 'changed';
await assert.rejects(countLoadedWire(client, wire, undefined, project), /template changed/);
changed = undefined;
const cancelled = new AbortController(); cancelled.abort();
const before = counts; await assert.rejects(countLoadedWire(client, wire, cancelled.signal, project), /abort/i);
assert.equal(counts, before);
changed = () => {throw Error('private SDK failure');};
await assert.rejects(countLoadedWire(client, wire, undefined, project), /private SDK failure/);
changed = undefined;
// Cancellation at any SDK boundary must not start the next operation, even
// when an SDK method resolves successfully while its client is being disposed.
for (const stopAt of ['listLoaded', 'getModelInfo', 'getLoadConfig',
  'getBasePredictionConfig', 'applyPromptTemplate', 'countTokens']) {
  const abort = new AbortController(), calls = [];
  const invoke = (name, value) => async () => {
    assert.equal(abort.signal.aborted, false, 'SDK operation started after abort: ' + name);
    calls.push(name);
    if (name === stopAt) abort.abort();
    return value;
  };
  const model = {
    getModelInfo: invoke('getModelInfo', {identifier: 'loaded', deviceIdentifier: null}),
    getLoadConfig: invoke('getLoadConfig', {contextLength: 32768}),
    getBasePredictionConfig: invoke('getBasePredictionConfig', {}),
    applyPromptTemplate: invoke('applyPromptTemplate', 'fixture'),
    countTokens: invoke('countTokens', 10),
  };
  const sdk = {llm: {listLoaded: invoke('listLoaded', [model])}};
  await assert.rejects(countLoadedWire(sdk, wire, abort.signal, project), /abort/i);
  assert.equal(calls.at(-1), stopAt);
}
for (const changedWire of [
  {...wire, messages: [{role: 'tool', content: 'result', tool_call_id: 'unknown'}]},
  {...wire, messages: [{role: 'user', content: [{type: 'text', text: 'x', extra: 1}]}]},
  {...wire, messages: [{role: 'assistant', content: '<think>', reasoning_content: 'collision'}]},
]) assert.throws(() => projectCapturedWire(changedWire, QWEN_TEMPLATE_SHA256));

const agent = {session: {surface: {replaceGeneration: 0}, eventAt() {}, requestHeader() {return {config: {}};}}};
const settings = {max_output_tokens: 512, effective_context_tokens: 8192, loaded_context_tokens: 32768};
const snapshot = {settings, route: {provider: 'qode-local', model: 'loaded'}};
const engine = {ctx: {llm: {}, tokenMeter: {measure: () => ({totalTokens: 3})}, get() {}, waterfall() {}}, config: {}};
let counted = 9000, reductions = 0, eligible = true, reduce = true, fail, fallback = false, seen = [], afterCount;
const guard = createContextGuard({getAgent: () => agent, getSnapshot: () => snapshot,
  getEngine: () => engine, isAgentRequest: () => eligible,
  async countPayload(payload, signal) {signal?.throwIfAborted(); seen.push(payload); if (fail) throw fail;
    afterCount?.();
    return fallback ? null : {input_tokens: counted, model: 'loaded', context_tokens: 32768};},
  async compact(_agent, trigger) {assert.equal(trigger, 'pressure'); reductions++;
    assert.ok(Number.isSafeInteger(this.config.headroomTokens));
    if (reduce) agent.session.surface.replaceGeneration++;}});
const options = {provider: 'qode-local', model: 'loaded', sessionId: 'chat'};
let providerCalls = 0;
async function* provider() {providerCalls++; const denial = await guard.admitPayload(options, wire);
  yield denial ? {type: 'finish', reason: {kind: 'error', failure: denial}} : {type: 'finish', reason: {kind: 'stop'}};}
result = await Array.fromAsync(guard.stream(options, provider));
assert.equal(result[0].reason.failure.code, COMPACTED); assert.equal(reductions, 1);
assert.deepEqual(await guard.requestError({agent, provider: 'qode-local', failure: result[0].reason.failure}, () => null), {kind: 'retry'});
assert.equal(await guard.requestError({agent, failure: result[0].reason.failure}, () => 'no-grant'), 'no-grant');
counted = 100;
const rebuilt = {...wire, messages: [{role: 'user', content: 'fresh summary'}]};
assert.equal(await guard.admitPayload(options, rebuilt), undefined);
assert.equal(seen.at(-1), rebuilt); assert.equal(seen.length, 2);
reduce = false; counted = 9000;
assert.equal((await guard.admitPayload(options, wire)).code, EXCEEDED);
assert.equal(await guard.admitPayload({...options, purpose: 'compaction'}, wire), undefined);
assert.equal(seen.length, 3);
fallback = true; assert.equal(await guard.admitPayload(options, wire), undefined);
await assert.rejects(guard.admitPayload({...options, signal: cancelled.signal}, wire), /abort/i);
await assert.rejects(guard.admitPayload(options, {...wire, model: 'new'}), /changed/);
fallback = false; fail = Error('changed during count');
await assert.rejects(guard.admitPayload(options, wire), /changed during count/);
fail = undefined; counted = 100;
const requested = {...options, maxTokens: settings.max_output_tokens};
const reduced = {...wire, max_tokens: 1};
assert.equal(await guard.admitPayload(requested, reduced), undefined);
assert.equal(reduced.max_tokens, settings.max_output_tokens);
assert.deepEqual(seen.at(-1), reduced);
// No restored cap may escape after failed counting, overflow or cancellation.
for (const mode of ['unsupported', 'overflow', 'cancelled']) {
  const abort = new AbortController();
  const input = {...wire, max_tokens: 1};
  fallback = mode === 'unsupported';
  counted = mode === 'overflow' ? 9000 : 100;
  afterCount = mode === 'cancelled' ? () => abort.abort() : undefined;
  if (mode === 'cancelled')
    await assert.rejects(guard.admitPayload({...requested, signal: abort.signal}, input), /abort/i);
  else {
    const denial = await guard.admitPayload(requested, input);
    assert.equal(denial?.code, mode === 'overflow' ? EXCEEDED : undefined);
  }
  assert.equal(input.max_tokens, 1);
}
afterCount = undefined; fallback = false; counted = 100;
// Unexpected changes cannot be treated as a known provider estimate clamp.
for (const [request, cap] of [[options, 1], [{...requested, maxTokens: 64}, 1],
  [requested, 0], [requested, 1024], [requested, undefined]]) {
  const input = {...wire, max_tokens: cap}, previous = seen.length;
  assert.equal(await guard.admitPayload(request, input), undefined);
  assert.equal(input.max_tokens, cap); assert.equal(seen.length, previous);
}
// Summary admission may restore its own bounded output cap, but must never
// start another summary or mutate history while admitting the current one.
const summaryOptions = {...options, purpose: 'compaction', maxTokens: 256};
const summaryWire = {...wire, max_tokens: 1};
const beforeSummary = reductions;
assert.equal(await guard.admitPayload(summaryOptions, summaryWire), undefined);
assert.equal(summaryWire.max_tokens, 256);
assert.deepEqual(seen.at(-1), summaryWire);
counted = 9000;
const oversizedSummary = {...wire, max_tokens: 1};
assert.equal((await guard.admitPayload(summaryOptions, oversizedSummary)).code, EXCEEDED);
assert.equal(oversizedSummary.max_tokens, 1);
assert.equal(reductions, beforeSummary);
fallback = true;
assert.equal(await guard.admitPayload(summaryOptions, oversizedSummary), undefined);
assert.equal(oversizedSummary.max_tokens, 1);
console.log('Exact count identity, cancellation, fallback and native rebuild boundaries passed.');
