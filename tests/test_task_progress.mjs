import assert from 'node:assert/strict';
import {apply} from '../scripts/deepseek_runtime/task-progress/index.mjs';

const events = new Map(), agents = new Map(), routes = new Map();
const ctx = {agents, on: (name, callback) => events.set(name, callback),
  provide() {}, effect: effect => effect(),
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
for (const [kind, phase] of [['error', 'failed'], ['blocked', 'blocked'], ['max-tokens', 'limited'], ['extension', 'stopped']]) {
  session('turn/end', {reason: {kind}});
  assert.equal((await snapshot('first')).phase, phase);
}
// The observer delegates exceptions and never changes an approval decision.
await assert.rejects(events.get('approval/request')({agent}, async () => { throw new Error('native denial'); }), /native denial/);
