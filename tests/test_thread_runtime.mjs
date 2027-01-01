import assert from 'node:assert/strict';
import {COMPACTED, EXCEEDED, compactionView, createContextGuard, effectiveSettings} from '../scripts/deepseek_runtime/thread-settings/context.mjs';
import {reasoningPayload, streamWithLocalSettings} from '../scripts/deepseek_runtime/thread-settings/reasoning.mjs';

const model = {id: 'loaded', contextWindow: 32768};
const saved = {context_tokens: 8192, max_output_tokens: 1024, temperature: .2};
// The reservation uses the selected summary request and tool envelope in a tight
// logical window. With no space the native summarizer should never see a request.
{
  const admitted = [], archives = [];
  const meter = {measure: () => ({totalTokens: 100, surfaceTokens: 80}),
    estimateMessage: message => message.content[0].text.length};
  const engine = {config: {}, ctx: {llm: {async *stream(options) { admitted.push(options); }},
    tokenMeter: meter, get() {}, waterfall() {}},
    async summarize(input) {
      for await (const _part of this.ctx.llm.stream({...input, purpose: 'compaction', provider: 'qode-local', model: 'fixture'})) {}
      return {summary: [{type: 'text', text: 'Done'}]};
    }};
  const maintenance = {root: '/private', async archiveLocation() {}, async saveTextFile(opts) {
    archives.push(opts.content);
    return {path: '/private/source.jsonl', bytes: Buffer.byteLength(opts.content)};
  }};
  const view = compactionView(engine, {...saved, effective_context_tokens: 128},
    {provider: 'qode-local', model: 'fixture'}, maintenance);
  const session = {id: 'session-test', requestHeader: () => undefined};
  const request = n => ({messages: [{role: 'user', content: [{type: 'text', text: 'a'.repeat(n)}]}]});
  assert.equal((await view.summarize(request(90), {session})).maxTokens, 18);
  assert.equal(admitted[0].maxTokens, 18);
  const recovered = await view.summarize(request(108), {session});
  assert.match(recovered.summary[0].text, /source\.jsonl/);
  assert.equal(admitted.length, 1);
  assert.equal(archives.length, 1);
}

const effective = effectiveSettings(saved, {}, model);
assert.equal(effective.effective_context_tokens, 8192);
assert.equal(effectiveSettings(saved, {context_tokens: 65536}, model).effective_context_tokens, 32768);
assert.deepEqual(saved, {context_tokens: 8192, max_output_tokens: 1024, temperature: .2});
assert.throws(() => effectiveSettings(saved, {temperature: NaN}, model), /temperature/);
assert.throws(() => effectiveSettings(saved, {context_tokens: 512}, model), /output limit/);
assert.throws(() => effectiveSettings(saved, {}, null), /Load one model/);

const thinkingModel = {...model, reasoning: {default: 'on', budget: false, options: [
  {value: 'off', native_effort: 'minimal'}, {value: 'on', native_effort: 'medium'},
]}};
assert.equal(effectiveSettings(saved, {}, thinkingModel).native_reasoning_effort, undefined);
assert.equal(effectiveSettings({...saved, reasoning_effort: 'off'}, {}, thinkingModel).native_reasoning_effort, 'minimal');
assert.equal(effectiveSettings({...saved, reasoning_effort: 'on'}, {}, thinkingModel).native_reasoning_effort, 'medium');
assert.throws(() => effectiveSettings({...saved, reasoning_effort: 'high'}, {}, thinkingModel), /unavailable/);
const budgeted = {...saved, reasoning_effort: 'on', reasoning_budget_tokens: 128};
assert.throws(() => effectiveSettings(budgeted, {}, thinkingModel), /budgets are unavailable/);
const overridden = effectiveSettings(budgeted, {reasoning_effort: 'off'}, thinkingModel);
assert.equal(overridden.native_reasoning_effort, 'minimal');
assert.equal(overridden.reasoning_budget_tokens, undefined);
assert.equal(budgeted.reasoning_budget_tokens, 128);
assert.throws(() => effectiveSettings(budgeted, {max_output_tokens: 128},
  {...thinkingModel, reasoning: {...thinkingModel.reasoning, budget: true}}), /below the maximum output tokens/);

const route = {provider: 'qode-local', id: 'loaded'};
const payload = {model: 'loaded', reasoning_effort: 'medium', max_tokens: 1024};
async function* budgetedProvider() {
  await Promise.resolve();
  yield reasoningPayload(payload, route);
}
const binding = 'a'.repeat(64);
const nestedBinding = 'b'.repeat(64);
const streams = await Promise.all([32, 64, undefined].map((tokens, index) =>
  Array.fromAsync(streamWithLocalSettings('loaded', String(index).repeat(64), tokens, budgetedProvider))));
assert.deepEqual(streams, [[{...payload, _qode_model_binding: '0'.repeat(64), thinking_budget_tokens: 32}],
  [{...payload, _qode_model_binding: '1'.repeat(64), thinking_budget_tokens: 64}],
  [{...payload, _qode_model_binding: '2'.repeat(64)}]]);
assert.equal(reasoningPayload(payload, route), undefined);
assert.deepEqual(payload, {model: 'loaded', reasoning_effort: 'medium', max_tokens: 1024});
await assert.rejects(Array.fromAsync(streamWithLocalSettings('loaded', binding, 1024, budgetedProvider)), /leave room/);
await assert.rejects(Array.fromAsync(streamWithLocalSettings('other', binding, 32, budgetedProvider)), /model changed/);
async function* nestedProvider() {
  yield* streamWithLocalSettings('loaded', undefined, undefined, budgetedProvider);
  yield* streamWithLocalSettings('loaded', nestedBinding, undefined, budgetedProvider);
  yield reasoningPayload(payload, route);
}
assert.deepEqual(await Array.fromAsync(streamWithLocalSettings('loaded', binding, 64, nestedProvider)),
  [undefined, {...payload, _qode_model_binding: nestedBinding}, {...payload, _qode_model_binding: binding, thinking_budget_tokens: 64}]);

let current = 10, measurements = 0;
const ctx = {llm: {async resolveModelInfo() {return {context: {contextWindow: 32768}};}},
  tokenMeter: {measure() {measurements++; return {totalTokens: current};}}, get() {}, waterfall() {}};
const engine = {ctx, config: {auto: false, headroomTokens: 65536, maxTokens: 65536}};
const views = [8192, 16384, 32768].map(context_tokens => compactionView(engine,
  effectiveSettings({...saved, context_tokens}, {}, model), {provider: 'qode-local', model: 'loaded'}));
assert.deepEqual(await Promise.all(views.map(async view =>
  (await view.ctx.llm.resolveModelInfo()).context.contextWindow)), [8192, 16384, 32768]);
assert.equal((await ctx.llm.resolveModelInfo()).context.contextWindow, 32768);
assert.equal(engine.config.headroomTokens, 65536);
assert.equal(views[0].config.summarizationModel, 'loaded');

const agent = {session: {id: 'chat', surface: {replaceGeneration: 0}}};
const snapshot = {settings: effective, route: {provider: 'qode-local', model: 'loaded'}};
let calls = 0, reductions = 0, reduceTo = 100, compactError, afterNoReduction;
const guard = createContextGuard({getAgent: () => agent, getBinding: () => binding, getSnapshot: () => snapshot,
  getEngine: () => engine, isAgentRequest: () => true,
  async compact(_agent, trigger, signal) {
    reductions++;
    signal?.throwIfAborted();
    if (compactError) throw compactError;
    if (reduceTo === null) { current = afterNoReduction ?? current; return null; }
    agent.session.surface.replaceGeneration++;
    current = reduceTo;
    return {trigger};
  }});
const options = {provider: 'qode-local', model: 'loaded', sessionId: 'chat'};
async function* provider() { calls++; yield {type: 'finish', reason: {kind: 'stop'}}; }
const chunks = async opts => Array.fromAsync(guard.stream({...options, ...opts}, provider));
await chunks(); assert.equal(calls, 1); assert.equal(measurements, 1);
current = 10000;
let result = await chunks();
assert.equal(calls, 1); assert.equal(result[0].reason.failure.code, COMPACTED);
assert.deepEqual(await guard.requestError({agent, failure: result[0].reason.failure}, () => undefined), {kind: 'retry'});
assert.equal(await guard.requestError({agent, failure: result[0].reason.failure}, () => 'unchanged'), 'unchanged');
await chunks(); assert.equal(calls, 2);
guard.clear(agent); current = 10000; reduceTo = null;
result = await chunks();
assert.equal(result[0].reason.failure.code, EXCEEDED); assert.equal(calls, 2);
assert.match(result[0].reason.failure.message, /No model request was sent/);
current = 6600; afterNoReduction = 9000;
result = await chunks();
assert.equal(result[0].reason.failure.code, EXCEEDED); assert.equal(calls, 2);
afterNoReduction = undefined;
await chunks({purpose: 'compaction'}); assert.equal(calls, 3);
await chunks({provider: 'other'}); assert.equal(calls, 4);
guard.clear(agent); current = 10000; compactError = new Error('summary unavailable');
result = await chunks(); assert.match(result[0].reason.failure.message, /summary unavailable/);
const abort = new AbortController(); abort.abort();
await assert.rejects(chunks({signal: abort.signal}), /abort/i);
compactError = undefined; reduceTo = 10000; guard.clear(agent);
for (let i = 0; i < 2; i++) {
  result = await chunks(); assert.equal(result[0].reason.failure.code, COMPACTED);
  assert.deepEqual(await guard.requestError({agent, failure: result[0].reason.failure}, () => undefined), {kind: 'retry'});
}
result = await chunks(); assert.equal(result[0].reason.failure.code, EXCEEDED);
assert.equal(calls, 4);
assert.equal(await guard.requestError({agent, failure: {code: COMPACTED}}, () => 'no-grant'), 'no-grant');
current = 100;
await chunks(); assert.equal(calls, 5);
current = 10000;
result = await chunks(); assert.equal(result[0].reason.failure.code, COMPACTED);
assert.equal(await guard.requestError({agent, provider: 'custom', failure: {code: 'CONTEXT_WINDOW_EXCEEDED'}},
  () => 'native-provider-policy'), 'native-provider-policy');
console.log('Thread runtime policy checks passed.');
