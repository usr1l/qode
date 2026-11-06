import assert from 'node:assert/strict';
import {COMPACTED, EXCEEDED, compactionView, createContextGuard, effectiveSettings, reasoningSelection} from '../scripts/deepseek_runtime/thread-settings/context.mjs';

const model = {id: 'loaded', contextWindow: 32768};
const saved = {context_tokens: 8192, max_output_tokens: 1024, temperature: .2};
const effective = effectiveSettings(saved, {}, model);
assert.equal(effective.effective_context_tokens, 8192);
assert.equal(effectiveSettings(saved, {context_tokens: 65536}, model).effective_context_tokens, 32768);
assert.deepEqual(saved, {context_tokens: 8192, max_output_tokens: 1024, temperature: .2});
assert.throws(() => effectiveSettings(saved, {temperature: NaN}, model), /temperature/);
assert.throws(() => effectiveSettings(saved, {context_tokens: 512}, model), /output limit/);
assert.throws(() => effectiveSettings(saved, {}, null), /Load one model/);
const thinkingModel = {...model, reasoning: {options: [
  {value: 'none', native_effort: 'minimal'}, {value: 'medium', native_effort: 'medium'}]}};
assert.equal(reasoningSelection(saved, thinkingModel), undefined);
assert.equal(reasoningSelection({...saved, reasoning_effort: 'default'}, thinkingModel), undefined);
assert.equal(reasoningSelection({...saved, reasoning_effort: 'none'}, thinkingModel), 'minimal');
assert.equal(reasoningSelection({...saved, reasoning_effort: 'medium'}, thinkingModel), 'medium');
assert.throws(() => effectiveSettings({...saved, reasoning_effort: 'none'}, {}, model), /unavailable/);
assert.throws(() => effectiveSettings({...saved, reasoning_effort: 'high'}, {}, thinkingModel), /unavailable/);

let current = 10;
const ctx = {llm: {async resolveModelInfo() {return {context: {contextWindow: 32768}};}},
  tokenMeter: {measure() {return {totalTokens: current};}}, get() {}, waterfall() {}};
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
let calls = 0, reductions = 0, reduceTo = 100, compactError;
const guard = createContextGuard({getAgent: () => agent, getSnapshot: () => snapshot,
  getEngine: () => engine, isAgentRequest: () => true,
  async compact(_agent, trigger, signal) {
    reductions++;
    signal?.throwIfAborted();
    if (compactError) throw compactError;
    if (reduceTo === null) return null;
    agent.session.surface.replaceGeneration++;
    current = reduceTo;
    return {trigger};
  }});
const options = {provider: 'qode-local', model: 'loaded', sessionId: 'chat'};
async function* provider() { calls++; yield {type: 'finish', reason: {kind: 'stop'}}; }
const chunks = async opts => Array.fromAsync(guard.stream({...options, ...opts}, provider));
await chunks(); assert.equal(calls, 1);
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
