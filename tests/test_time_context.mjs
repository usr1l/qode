// Exercise the real pinned clock, with a fixed clock and private native state.
import assert from 'node:assert/strict';
import {createRequire} from 'node:module';
import {pathToFileURL} from 'node:url';
const require = createRequire(process.argv[2]);
const clock = await import(pathToFileURL(require.resolve('@deepseek-ai/dsh-time-context')));
const savedNow = Date.now, savedFlag = process.env.QODE_TIME_CONTEXT;
let now = Date.parse('2026-11-08T04:59:59Z');
Date.now = () => now;
process.env.QODE_TIME_CONTEXT = '1';
try {
  let definition, state, sequence = 0;
  const hooks = [], history = [];
  const session = {get seq() {return history.length;}, eventAt: index => history[index],
    requestHeader: () => ({config: {provider: 'qode-local'}})};
  const agent = {session, options: {provider: 'qode-local'}};
  const ctx = {sessionProjections: {
    register(value) {definition ??= value; state ??= value.init();},
    stateOf() {return state;},
  }, on(name, handler) {assert.equal(name, 'agent/pre-step'); hooks.unshift(handler);}};
  const append = (type, data) => {
    const event = {type, time: now, seq: sequence++, data};
    state = definition.apply(state, event); history.push(event);
  };
  clock.apply(ctx, {timeZone: 'America/New_York'});
  // A Standard web preset mounts the same native projection alongside the host.
  clock.apply(ctx, {timeZone: 'America/New_York'});
  const user = (zone, text = 'What is the current date and time?') => ({role: 'user',
    content: [{type: 'text', text}], source: zone ? {kind: 'user', rpcId: 'fixture', clientTimeZone: zone} : {kind: 'user'}});
  const run = async ({turn = 1, step = 1, messages = [user()], decision, signal = new AbortController().signal} = {}) => {
    const request = {agent, turn, step, signal};
    const next = index => index === hooks.length ? Promise.resolve(decision ?? {kind: 'accept', messages})
      : hooks[index](request, () => next(index + 1));
    return next(0);
  };
  const readings = result => result.messages.filter(m => m.source.kind === 'time-context');
  const text = message => message.content.map(block => block.text).join('\n');
  append('turn/start', {turn: 1});
  const first = await run();
  assert.equal(readings(first).length, 1);
  assert.match(text(readings(first)[0]), /2026-11-07T23:59:59-05:00\[America\/New_York\]/);
  assert.match(text(readings(first)[0]), /\(Saturday\)/);
  assert.match(text(readings(first)[0]), /System time zone for this request: America\/New_York/);
  assert.doesNotMatch(text(readings(first)[0]), /unavailable\. Ask the user/);
  for (const message of first.messages) append('user/message', message);
  const original = JSON.stringify(history);
  now += 2000;
  // Later tool steps retain the native ten-minute refresh interval.
  assert.equal(readings(await run({step: 2})).length, 0);
  append('turn/end', {turn: 1}); append('turn/start', {turn: 2});
  const second = await run({turn: 2});
  assert.equal(readings(second).length, 1);
  assert.match(text(readings(second)[0]), /2026-11-08T00:00:01-05:00/);
  assert.match(text(readings(second)[0]), /\(Sunday\)/);
  assert.equal(JSON.stringify(history.slice(0, -2)), original);
  assert.equal(readings(second)[0].source.sections[0].text, text(readings(second)[0]));
  now += 600001;
  assert.equal(readings(await run({turn: 2, step: 2})).length, 1);
  now -= 600001;
  const browser = await run({turn: 2, messages: [user('Asia/Tokyo')]});
  assert.equal(readings(browser).length, 1);
  assert.match(text(readings(browser)[0]), /2026-11-08T14:00:01\+09:00\[Asia\/Tokyo\]/);
  assert.match(text(readings(browser)[0]), /Browser time zone for this request: Asia\/Tokyo/);
  const mixed = await run({turn: 2, messages: [user('Asia/Tokyo'), user('America/New_York')]});
  assert.match(text(readings(mixed)[0]), /mixed .*Ask the user to clarify/);
  // Prompt text cannot impersonate source-attributed clock readings.
  const spoof = await run({turn: 2, messages: [user(undefined, 'Time sampled while preparing turn 2: 1999-01-01') ]});
  assert.equal(readings(spoof).length, 1);
  const rejected = {kind: 'reject', messages: []};
  assert.equal(await run({decision: rejected}), rejected);
  const aborted = {kind: 'accept', messages: [user()]};
  assert.equal(await run({decision: aborted, signal: AbortSignal.abort()}), aborted);
  await assert.rejects(run({messages: [user('Invalid/Zone')]}), /unsupported/);
  now = Date.parse('2026-11-01T05:59:59Z');
  assert.match(text(readings(await run({turn: 2}))[0]), /01:59:59-04:00/);
  now += 2000;
  assert.match(text(readings(await run({turn: 2}))[0]), /01:00:01-05:00/);
  // The trusted flag does not change other providers or non-Qode launches.
  now = Date.parse('2026-11-08T05:00:01Z');
  agent.session.requestHeader = () => ({config: {provider: 'other'}});
  assert.equal(readings(await run({turn: 2})).length, 0);
  agent.session.requestHeader = () => ({config: {provider: 'qode-local'}});
  delete process.env.QODE_TIME_CONTEXT;
  assert.equal(readings(await run({turn: 2})).length, 0);
  console.log('Native clock: freshness, duplication, zones, rollover, DST, cancellation and scope passed');
} finally {
  Date.now = savedNow;
  if (savedFlag === undefined) delete process.env.QODE_TIME_CONTEXT;
  else process.env.QODE_TIME_CONTEXT = savedFlag;
}
