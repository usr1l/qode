// Controlled clock/fetch only. No HTTP request or native agent/browser is launched.
import assert from 'node:assert/strict';
import {createRequire} from 'node:module';
import {pathToFileURL} from 'node:url';
const target = new URL('../scripts/deepseek_runtime/shared-model/index.mjs', import.meta.url);
const runtime = process.env.QODE_DSH_PACKAGE;
if (!runtime) throw new Error('Pass the pinned private runtime package through QODE_DSH_PACKAGE.');
const require = createRequire(runtime);
const {createVolatile} = await import(pathToFileURL(require.resolve('@deepseek-ai/cosmokit')));
const {apply} = await import(target);
const original = {fetch: globalThis.fetch, now: Date.now, setInterval: globalThis.setInterval,
  clearInterval: globalThis.clearInterval, package: process.env.QODE_DSH_PACKAGE};
let now = 100000, calls = 0, responseModel = 'first', responseError = false, release;
let binding = 'a'.repeat(64);
const agent = {};
const context = () => ({agent, signal: new AbortController().signal});
const local = async () => ({provider: 'qode-local', model: 'first'});
const times = [], hooks = new Map(), timers = new Set();
const provider = {options: {id: 'llm-pi-ai'}, moduleNamespace: {Config: ({providers}) => ({providers: createVolatile(providers)})},
  fiber: {await: async () => {}, config: {providers: createVolatile({'qode-local': {models: []}})}, ctx: {emit() {}}}};
const defaults = {options: {id: 'agent-default-model'}, fiber: {config: {model: createVolatile('first')}}};
const ctx = {fiber: {entry: {parent: {tree: {entries: () => [provider, defaults]}}}},
  provide(name, value) {this[name] = value;},
  on(name, callback) {hooks.set(name, callback);}};
try {
  process.env.QODE_DSH_PACKAGE = runtime;
  Date.now = () => now;
  globalThis.setInterval = (callback, period) => {const timer = {callback, period, unref(){}};timers.add(timer);return timer;};
  globalThis.clearInterval = timer => timers.delete(timer);
  globalThis.fetch = async () => {
    calls++; times.push(now);
    if (release) await new Promise(resolve => {release = resolve;});
    const model = {id: responseModel, name: responseModel, contextWindow: 32768};
    return {ok: !responseError, status: responseError ? 503 : 200,
      text: async () => JSON.stringify({_qode_model_binding: binding, data: [model], qode: {status: 'loaded', model, models: [model]}})};
  };
  await apply(ctx, {endpoint: 'http://controlled.invalid/v1'});
  assert.equal(calls, 1);
  const initialTimers = timers.size;
  assert.equal(initialTimers, 0, 'UI owners poll status; request hooks refresh headless turns');
  // Native timer at even seconds; composer at odd seconds, no 200ms coincidence.
  for (let second = 1; second <= 10; second++) {
    now = 100000 + second * 1000;
    if (second % 2 === 0) for (const timer of timers) timer.callback();
    else await ctx.qodeSharedModel.refresh();
    await new Promise(resolve => setImmediate(resolve));
  }
  const steadyCalls = calls - 1;
  // No user interface for the next ten seconds. Autonomous timer is the only work.
  const beforeIdle = calls;
  for (let second = 12; second <= 20; second += 2) {
    now = 100000 + second * 1000;
    for (const timer of timers) timer.callback();
    await new Promise(resolve => setImmediate(resolve));
  }
  const idleCalls = calls - beforeIdle;
  assert.equal(steadyCalls, 5); assert.equal(idleCalls, 0);
  // A model change is observed by assembly/request even with no background work.
  now += 1000; responseModel = 'second';
  const firstTurn = context();
  const assembled = await hooks.get('system-prompt/assemble')({}, firstTurn, async () => ({variables: {provider: 'qode-local', model: 'first'}}));
  assert.equal(assembled.variables.model, 'second');
  assert.equal((await hooks.get('agent/request')(firstTurn, local)).model, 'second');
  assert.ok(!JSON.stringify(await ctx.qodeSharedModel.refresh()).includes(binding));
  // The UI can observe a replacement while a tool is still running.
  now += 1000; binding = 'b'.repeat(64);
  await ctx.qodeSharedModel.refresh();
  await assert.rejects(hooks.get('agent/request')(firstTurn, local), /model changed/);
  await assert.rejects(hooks.get('system-prompt/assemble')({variables: await local()}, firstTurn,
    async () => ({variables: await local()})), /model changed/);
  // A queued turn has its own signal even when the agent has not gone idle.
  const secondTurn = context();
  responseModel = 'third'; binding = 'c'.repeat(64);
  const request = await hooks.get('agent/request')(secondTurn, local);
  assert.equal((await ctx.qodeSharedModel.forTurn(agent, secondTurn.signal)).binding, binding);
  assert.ok(!JSON.stringify(request).includes(binding));
  assert.equal(request.model, 'third');
  assert.equal(defaults.fiber.config.model.get(), 'third');
  // Concurrent UI/request refreshes coalesce; current 200ms freshness stays unchanged.
  now += 1000; const beforeConcurrent = calls; release = true;
  const first = ctx.qodeSharedModel.refresh(); const second = ctx.qodeSharedModel.refresh();
  assert.equal(calls, beforeConcurrent + 1); release(); release = undefined;
  await Promise.all([first, second]); await ctx.qodeSharedModel.refresh();
  assert.equal(calls, beforeConcurrent + 1);
  now += 1000; responseError = true;
  assert.equal((await ctx.qodeSharedModel.refresh()).status, 'unavailable');
  await assert.rejects(hooks.get('agent/request')(context(), local), /unavailable/);
  now += 1000; responseError = false;
  assert.equal((await ctx.qodeSharedModel.refresh()).model.id, 'third');
  binding = undefined;
  await assert.rejects(hooks.get('agent/request')(context(), local), /identity/);
  const remote = {provider: 'other', model: 'remote'};
  assert.equal(await hooks.get('agent/request')({}, async () => remote), remote);
  // The native web session can override a local default during assembly.
  const selected = {variables: remote};
  assert.equal(await hooks.get('system-prompt/assemble')({variables: await local()}, context(), async () => selected), selected);
  await assert.rejects(hooks.get('system-prompt/assemble')({variables: await local()}, context(),
    async () => ({variables: await local()})), /identity/);
  await hooks.get('dispose')();
  assert.equal(timers.size, 0);
  await assert.rejects(ctx.qodeSharedModel.refresh(), /closed/);
  console.log(JSON.stringify({kind: 'controlled-service-clock', target, initialTimers,
    tenSecondsWithOneOutOfPhaseComposer: steadyCalls, tenSecondsWithoutComposer: idleCalls,
    requestAndAssemblyAdoptChangedModel: true, unavailableRecovery: true,
    concurrentRefreshCoalesces: true, native200msFreshnessPreserved: true,
    limitation: 'Deterministic fetch counts, no live request latency or browser behavior measurement.'}, null, 2));
} finally {
  globalThis.fetch = original.fetch; Date.now = original.now;
  globalThis.setInterval = original.setInterval; globalThis.clearInterval = original.clearInterval;
  if (original.package === undefined) delete process.env.QODE_DSH_PACKAGE;
  else process.env.QODE_DSH_PACKAGE = original.package;
}
