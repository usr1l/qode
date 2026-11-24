// Client-only regression with an authenticated-endpoint stand-in. No provider is started.
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {runInNewContext} from 'node:vm';

let factory, slot, effect, timer, cursor = 0, state = [];
const requests = [];
const now = 20_000;
const React = {
  Fragment: Symbol('Fragment'),
  createElement: (type, props, ...children) => ({type, props, children: children.flat()}),
  useState(initial) {
    const index = cursor++;
    if (!(index in state)) state[index] = initial;
    return [state[index], next => {state[index] = typeof next === 'function' ? next(state[index]) : next;}];
  },
  useEffect: callback => {effect = callback;},
  useId: () => 'details-title',
  useRef: () => ({current: null}),
};
const base = {phase: 'waiting', label: 'Waiting for model output', action: 'Reviewing gathered records',
  prefill_percent: 37, started_at: 1000, last_activity_at: 11_000, step: 5, requests: 5, tools_completed: 2, turn_id: 4};
const entries = [
  {id: 1, kind: 'approach', text: 'Read the supplied evidence.'},
  {id: 2, kind: 'evidence', text: '<img src=x> Matched the original passage.'},
  {id: 2, kind: 'compaction', text: 'Duplicate ID'},
  {id: 3, kind: 'evidence', text: '<img src=x> Matched the original passage.'},
];
let next = {...base, checkpoints: entries};
runInNewContext(readFileSync(new URL('../scripts/deepseek_runtime/task-progress/client.js', import.meta.url), 'utf8'), {
  window: {__ModuleLoader__: {load: module => {factory = module.factory;}}},
  Date: {now: () => now}, AbortController, AbortSignal,
  fetch: async (url, options) => {requests.push({url, signal: options.signal}); return {ok: true, json: async () => next};},
  setTimeout: callback => {timer = callback; return 1;}, clearTimeout: () => {timer = undefined;},
});
factory(() => React).apply({slots: {inject: (_name, register) => register(),
  register: (_options, component) => {slot = component;}}});
const mount = slot({sessionId: 'first-chat'}), other = slot({sessionId: 'other-chat'});
assert.notEqual(mount.props.key, other.props.key);
const render = component => {cursor = 0; return component.type(component.props);};
const text = node => typeof node === 'string' ? node : node?.children?.map(text).join(' ') ?? '';
const tick = () => new Promise(resolve => setImmediate(resolve));
assert.equal(render(mount), null);
const cleanup = effect();
await tick();
assert.equal(requests[0].url, '/api/qode/task-progress?session_id=first-chat');
let tree = render(mount);
assert.equal(text(tree.children[0]), 'Reviewing gathered records · Waiting for model output · Prefill 37%');
assert.doesNotMatch(text(tree), /Model requests|Tools completed|Step 5|Last activity/);
const list = render(tree.children[2]);
assert.deepEqual([...list.children.map(text)], ['Read the supplied evidence.', '<img src=x> Matched the original passage.']);
assert(list.children.every(child => child.type === 'li'));

next = {...base, phase: 'tools', label: 'Using read', action: 'Using read', prefill_percent: undefined, checkpoints: entries};
await timer();
tree = render(mount);
assert.equal(text(tree.children[0]), 'Using read');
assert.equal(render(tree.children[2]).children.length, 2);
next = {...base, phase: 'completed', label: 'Turn complete', checkpoints: entries};
await timer();
tree = render(mount);
assert.equal(text(tree.children[0]), 'Turn complete');
assert.equal(render(tree.children[2]).children.length, 2);

state = [true];
const details = render(tree.children[1]);
const diagnostics = details.children[1].children.at(-1);
state = [{tokens: {reported_requests: 0}, tools: {completed: 2, failed: 0, active: 0, busy_ms: 5},
  approvals: {count: 0, busy_ms: 0}, compaction: {count: 0, failures: 0, busy_ms: 0}, model_requests: 5,
  duration_ms: 10_000, first_visible_output_ms: 27, model_busy_ms: 5000, coverage: {relay: 'available'}}, ''];
assert.match(text(render(diagnostics)), /Step 5 Duration 10s/);
cleanup();
assert(requests.every(request => request.signal.aborted));
assert.equal(timer, undefined);

state = [];
assert.equal(render(other), null);
next = {phase: 'idle'};
const cleanOther = effect();
await tick();
assert.equal(requests.at(-1).url, '/api/qode/task-progress?session_id=other-chat');
assert.equal(render(other), null);
cleanOther();
console.log('Task progress activity, checkpoints, diagnostics and selected-chat isolation verified');
