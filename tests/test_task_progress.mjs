import assert from 'node:assert/strict';
import {apply} from '../scripts/deepseek_runtime/task-progress/index.mjs';

const events = new Map(), agents = new Map(), routes = new Map(), services = new Map();
const ctx = {agents, on: (name, callback) => events.set(name, callback),
  provide: (name, service) => services.set(name, service), effect: effect => effect(),
  inject: (_deps, callback) => callback({effect: effect => effect(),
    connection: {fetch: {register: value => { routes.set(value.path, value.fetch); }}}})};
apply(ctx, {web: true});
const route = routes.get('/api/qode/task-progress');
const agent = {options: {provider: 'qode-local'}, session: {id: 'first', header: {}, requestHeader: () => null}};
agents.set('first', agent);
const session = (type, data = {}, surfaceOp) => events.get('session/event')(agent.session, {type, data, surfaceOp});
const stream = frame => events.get('agent/assistant-stream')({agent, frame});
const snapshot = async id => (await route(new Request('http://localhost/api/qode/task-progress?session_id=' + id))).json();
session('turn/start'); session('step/start', {step: 1});
stream({type: 'start', attemptId: 'attempt'});
assert.equal((await snapshot('first')).phase, 'waiting');
assert.equal((await snapshot('other')).phase, 'idle');
assert.equal((await route(new Request('http://localhost/api/qode/task-progress?session_id=../bad'))).status, 400);
stream({type: 'chunk', chunk: {type: 'reasoning-delta', text: 'PRIVATE'}});
assert.equal((await snapshot('first')).phase, 'reasoning');
assert(!JSON.stringify(await snapshot('first')).includes('PRIVATE'));
session('tool/call', {callId: 'call', name: 'read\x1b\x07'});
let release; const pending = new Promise(resolve => { release = resolve; });
const approval = events.get('approval/request')({agent}, async () => { await pending; return 'rejected'; });
assert.equal((await snapshot('first')).phase, 'approval');
release(); assert.equal(await approval, 'rejected');
session('tool/result', {message: {toolCallId: 'call', isError: true}}, 'append');
assert.equal((await snapshot('first')).tools_failed, 1);
assert.equal((await snapshot('first')).active_tools, 0);
assert(!JSON.stringify(await snapshot('first')).includes('\x1b'));
session('turn/end', {reason: {kind: 'aborted'}});
assert.equal((await snapshot('first')).phase, 'interrupted');
session('turn/start');
assert.equal((await snapshot('first')).tools_failed, 0);
assert.equal((await snapshot('first')).requests, 0);
const progress = services.get('qodeDiagnostics');
session('turn/start', {turn: 4});
assert.equal((await snapshot('first')).turn_id, 4);
const call = (callId, name, args) => session('tool/call', {callId, name, arguments: JSON.stringify(args)});
const result = (callId, isError = false) => session('tool/result',
  {message: {toolCallId: callId, isError, content: [{type: 'text', text: 'TOOL OUTPUT'}]}}, 'append');
call('fetch', 'web_fetch', {url: 'https://user:password@example.com/report?token=SECRET#KEY'});
assert.equal((await snapshot('first')).action, 'Opening example.com/report');
result('fetch');
call('source', 'read', {path: 'reports/page-0063.txt'});
assert.equal((await snapshot('first')).action, 'Reading reports/page-0063.txt');
result('source');
call('search-local', 'bash', {command: 'cd reports && grep -n "rover" page-0037.txt | head -30'});
assert.equal((await snapshot('first')).action, 'Searching page-0037.txt');
result('search-local');
progress.researchObservation(agent, 'The same local retrieval again returned no evidence.');
progress.researchObservation(agent, 'The same local retrieval again returned no evidence.');
progress.contextEvent(agent, {phase: 'completed', before_tokens: 210000, after_tokens: 65000,
  measurement_basis: 'native-estimate', durable_progress: true});
const current = await snapshot('first');
assert.deepEqual(current.checkpoints.map(({id, kind}) => [id, kind]),
  [[1, 'approach'], [2, 'evidence'], [3, 'repeated'], [4, 'compaction']]);
assert.equal(current.checkpoints.at(-1).text, 'Compacted context from 210,000 to 65,000 estimated tokens.');
assert(!JSON.stringify(current).includes('TOOL OUTPUT'));
assert(!Object.hasOwn(current, 'prefill_percent'));
assert.equal((await snapshot('other')).phase, 'idle');
progress.contextEvent(agent, {phase: 'completed', before_tokens: 65000, after_tokens: 65000, durable_progress: false});
assert.equal((await snapshot('first')).checkpoints.length, 4);
session('turn/end', {reason: {kind: 'completed'}});
assert.equal((await snapshot('first')).checkpoints.length, 4);
assert(!Object.hasOwn(await snapshot('first'), 'action'));
session('turn/start', {turn: 5});
assert.deepEqual((await snapshot('first')).checkpoints, []);
for (const [kind, phase] of [['error', 'failed'], ['blocked', 'blocked'], ['max-tokens', 'limited'], ['extension', 'stopped']]) {
  session('turn/end', {reason: {kind}});
  assert.equal((await snapshot('first')).phase, phase);
}
// The observer delegates exceptions and never changes an approval decision.
await assert.rejects(events.get('approval/request')({agent}, async () => { throw new Error('native denial'); }), /native denial/);
