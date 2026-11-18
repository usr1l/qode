import assert from 'node:assert/strict';
import {apply} from '../scripts/deepseek_runtime/task-progress/index.mjs';

const events = new Map(), agents = new Map(), routes = new Map();
const plans = new Map();
const ctx = {agents, on: (name, callback) => events.set(name, callback),
  provide: (name, value) => events.set(name, value), effect: effect => effect(),
  get: name => name === 'qodeResearchPlan' ? {snapshot: agent => plans.get(agent)} : undefined,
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
session('turn/start');
const checkpoints = async () => (await snapshot('first')).research_checkpoints.map(entry => entry.text);
session('tool/call', {name: 'web_search', callId: 'search', arguments: '{"queries":["private test query"]}'});
assert.deepEqual(await checkpoints(), ['Searching for sources']);
session('tool/result', {message: {toolCallId: 'search'}, meta: {sources: [{}, {}]}}, 'append');
assert.deepEqual(await checkpoints(), ['Searching for sources', 'Search returned 2 source links']);
session('tool/call', {name: 'web_fetch', callId: 'old-source',
  arguments: '{"url":"https://user:password@first.test/path?private=key"}'});
session('tool/call', {name: 'web_fetch', callId: 'new-source', arguments: '{"url":"https://second.test/"}'});
session('tool/result', {message: {toolCallId: 'old-source', isError: true}}, 'append');
assert.equal((await checkpoints()).at(-1), 'Could not fetch first.test');
session('tool/result', {message: {toolCallId: 'new-source'}, meta: {statusCode: 404, url: 'https://second.test/'}}, 'append');
assert.equal((await checkpoints()).at(-1), 'second.test returned HTTP 404');
session('tool/call', {name: 'web_search', callId: 'pivot'});
assert.equal((await checkpoints()).at(-1), 'Returning to search for another source');
stream({type: 'chunk', chunk: {type: 'text-delta', text: 'PRIVATE_OUTPUT'}});
assert.equal((await checkpoints()).at(-1), 'Writing an update after checking sources');
const diagnostics = events.get('qodeDiagnostics');
diagnostics.contextEvent(agent, {phase: 'started'});
diagnostics.contextEvent(agent, {phase: 'completed'});
assert.deepEqual((await checkpoints()).slice(-2), ['Compacting earlier context', 'Context compaction complete']);
assert.equal((await checkpoints()).length, 6);
assert.doesNotMatch(JSON.stringify(await snapshot('first')), /private test query|password|private=key|PRIVATE_OUTPUT/);
session('turn/start');
assert.deepEqual(await checkpoints(), []);
session('tool/call', {name: 'recall_research_evidence', callId: 'recall', arguments: '{"query":"private recall term"}'});
assert.equal((await checkpoints()).at(-1), 'Looking for evidence from earlier in this chat');
session('tool/result', {message: {toolCallId: 'recall', content: [{type: 'text', text: 'private excerpt'}]},
  meta: {matched: true}}, 'append');
assert.equal((await checkpoints()).at(-1), 'Recovered earlier source evidence');
assert.doesNotMatch(JSON.stringify(await snapshot('first')), /private recall term|private excerpt/);

const item = {id: 'date', question: 'Find the official date', status: 'in_progress'};
session('tool/call', {name: 'update_research_plan', callId: 'draft',
  arguments: '{"items":[{"id":"unconfirmed","question":"Private draft","status":"pending"}]}'});
assert.equal((await snapshot('first')).research_plan, undefined);
plans.set(agent, {revision: 15, items: [{...item, evidence: 'private excerpt'}]});
session('tool/result', {message: {toolCallId: 'draft'}}, 'append');
assert.deepEqual((await snapshot('first')).research_plan, {revision: 15, items: [item]});
session('tool/call', {name: 'update_research_plan', callId: 'rejected'});
session('tool/result', {message: {toolCallId: 'rejected', isError: true}}, 'append');
assert.equal((await snapshot('first')).research_plan.revision, 15);
const resumed = {...agent, session: {...agent.session, id: 'resumed'}};
agents.set('resumed', resumed);
plans.set(resumed, {revision: 21, items: [{...item, status: 'supported'}]});
assert.deepEqual(await snapshot('resumed'), {phase: 'idle', research_plan: {
  revision: 21, items: [{...item, status: 'supported'}]}});
assert.deepEqual(await snapshot('other'), {phase: 'idle'});
