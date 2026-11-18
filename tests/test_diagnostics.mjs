import assert from 'node:assert/strict';
import {NativeDiagnostics, diagnosticsPayload, scopedRequest} from '../scripts/deepseek_runtime/task-progress/diagnostics.mjs';
import {apply} from '../scripts/deepseek_runtime/task-progress/index.mjs';

let now = 0;
const diagnostics = new NativeDiagnostics({clock: () => now, maxTools: 2});
diagnostics.requestStart(); now = 10; diagnostics.toolStart('private-id');
now = 20; diagnostics.toolStart('other'); diagnostics.toolStart('overflow');
diagnostics.approvalStart(); now = 25; diagnostics.approvalStart();
now = 30; diagnostics.toolEnd('private-id', false); diagnostics.approvalEnd();
now = 40; diagnostics.toolEnd('other', true); diagnostics.approvalEnd();
diagnostics.requestEnd(); diagnostics.visible(); diagnostics.contextEvent({phase: 'started', before_tokens: 900,
  measurement_basis: 'native-estimate', durable_progress: false, message: 'PRIVATE_CONTEXT'});
now = 50; diagnostics.contextEvent({phase: 'failed', before_tokens: 900, after_tokens: 700,
  measurement_basis: 'native-estimate', durable_progress: true}); diagnostics.finish();
now = 100;
let snapshot = diagnostics.snapshot();
assert.equal(snapshot.duration_ms, 50);
assert.equal(snapshot.model_busy_ms, 40);
assert.equal(snapshot.tools.busy_ms, 30);
assert.equal(snapshot.approvals.busy_ms, 20);
assert.equal(snapshot.compaction.busy_ms, 10);
assert.equal(snapshot.first_visible_output_ms, 40);
assert.equal(snapshot.tools.completed, 1); assert.equal(snapshot.tools.failed, 1);
assert.equal(snapshot.compaction.failures, 1); assert.equal(snapshot.compaction.durable_progress, true);
assert.equal(snapshot.dropped.tools, 1);
assert.equal(snapshot.tokens.input_tokens, null);
assert(!JSON.stringify(snapshot).includes('private-id'));
assert(!JSON.stringify(snapshot).includes('PRIVATE_CONTEXT'));
const tokens = {input_tokens: 40, output_tokens: 10, cached_input_tokens: 30, cache_write_tokens: null,
  reasoning_tokens: 5, total_tokens: 50, reported_requests: 1};
assert(diagnostics.acceptRelay({model_requests: 1, model_busy_ms: 4, dropped_requests: 0,
  dropped_tool_indexes: 0, tokens}));
tokens.input_tokens = 999;
snapshot = diagnostics.snapshot(); assert.equal(snapshot.tokens.input_tokens, 40);
snapshot.tokens.input_tokens = 999;
assert.equal(diagnostics.snapshot().tokens.input_tokens, 40);
assert.equal(snapshot.coverage.relay, 'available');
assert(!diagnostics.acceptRelay({model_requests: 'PRIVATE', tokens}));

// Concurrent/nested generators keep their explicit identities through every await.
const model = {provider: 'qode-local', id: 'fixture'};
const run = (session, wait) => scopedRequest({model: 'fixture'}, diagnostics.requestIdentity(session), async function* () {
  await wait;
  yield diagnosticsPayload({model: 'fixture', messages: []}, model);
  const nested = scopedRequest({model: 'fixture'}, null, async function* () {
    yield diagnosticsPayload({model: 'fixture'}, model);
  });
  assert.equal((await nested.next()).value, undefined); await nested.next();
});
let release;
const pending = new Promise(resolve => { release = resolve; });
const first = run('first', pending), second = run('second', Promise.resolve());
const one = first.next(), two = second.next();
assert.equal((await two).value._qode_diagnostics.session_id, 'second');
release(); assert.equal((await one).value._qode_diagnostics.session_id, 'first');
await first.next(); await second.next();
assert.equal(diagnosticsPayload({model: 'fixture'}, model), undefined);
await assert.rejects(async () => {
  for await (const _value of scopedRequest({model: 'old'}, diagnostics.requestIdentity('first'), async function* () {
    yield diagnosticsPayload({model: 'new'}, {...model, id: 'new'});
  })) { /* consume */ }
}, /loaded model changed/);

// Manual compaction has no turn/start event and still gets a bounded snapshot.
const events = new Map(), agents = new Map(), services = new Map(), routes = new Map();
const ctx = {agents, on: (name, callback) => events.set(name, callback), effect: callback => callback(),
  get: name => services.get(name), provide: (name, service) => services.set(name, service),
  inject: (_deps, callback) => callback({
    effect: effect => effect(), connection: {fetch: {register: route => routes.set(route.path, route.fetch)}}})};
apply(ctx, {web: true});
const agent = {options: {provider: 'qode-local'}, session: {id: 'manual', header: {}, requestHeader: () => null}};
agents.set('manual', agent);
services.get('qodeDiagnostics').contextEvent(agent, {phase: 'started', before_tokens: 1000, measurement_basis: 'native-estimate'});
services.get('qodeDiagnostics').contextEvent(agent, {phase: 'completed', before_tokens: 1000,
  after_tokens: 500, measurement_basis: 'native-estimate', durable_progress: true});
const route = routes.get('/api/qode/diagnostics');
assert.equal((await route(new Request('http://localhost/api/qode/diagnostics?session_id=../bad'))).status, 400);
assert.equal((await route(new Request('http://localhost/api/qode/diagnostics?session_id=missing'))).status, 404);
const manual = await (await route(new Request('http://localhost/api/qode/diagnostics?session_id=manual'))).json();
assert.equal(manual.compaction.count, 1); assert.equal(manual.compaction.after_tokens, 500);
assert.equal(manual.compaction.durable_progress, true);
assert.equal(manual.coverage.tokens, 'provider-reported');
process.stdout.write(JSON.stringify(snapshot));
