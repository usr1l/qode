import assert from 'node:assert/strict';
import {mkdtemp, writeFile, rm} from 'node:fs/promises';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {fileURLToPath} from 'node:url';
import {apply, createBridge} from '../scripts/deepseek_runtime/skill-preflight/index.mjs';
import {listObservation} from '../scripts/deepseek_runtime/skill-preflight/catalog.mjs';

const temporary = await mkdtemp(join(tmpdir(), 'qode-skill-check-'));
const helper = fileURLToPath(new URL('../scripts/skill_preflight.py', import.meta.url));
const config = {python: process.env.PYTHON ?? 'python3', helper, web: true};
const declaration = {name: 'sample', description: 'Fixture', source: 'runtime', provider: 'native-fixture',
  invocation: {modelInvocable: false, userInvocable: true},
  resourceBase: {kind: 'directory', path: temporary}, content: 'NO_MODEL_INPUT_OR_SCRIPT_EXECUTION',
  metadata: {qode_preflight: {version: 1, executables: [], files: ['helper.sh'],
    tools: ['read', 'bash', 'missing'], capabilities: ['arithmetic']}}};
await writeFile(join(temporary, 'helper.sh'), 'exit 99\n');
const agents = new Map();
const agent = {session: {header: {cwd: temporary}, requestHeader: () => ({tools: [{name: 'read'}]})}};
const schemas = () => [{name: 'read'}, {name: 'bash'}];
agent.ctx = {tools: {schemas}};
agents.set('session-a', agent);
let disposed, options, definitionsLoaded = 0;
const routes = new Map();
const ctx = {tools: {schemas}, get: () => undefined,
  skills: {async snapshot(input) {options = input; return {complete: true, skills: [declaration]};},
    async get(name) {definitionsLoaded++; return name === 'sample' ? declaration : undefined;}},
  provide(key, value) {this[key] = value;},
  on(event, listener) {assert.equal(event, 'dispose'); disposed = listener;},
  inject(dependencies, callback) {
    assert.deepEqual(dependencies, ['connection', 'agents']);
    callback({agents, effect(fn) {fn();}, connection: {fetch: {register(value) {routes.set(value.path, value); return () => {};}}}});
  }};
try {
  apply(ctx, config);
  const route = routes.get('/api/qode/skills/check');
  const listRoute = routes.get('/api/qode/skills/list');
  assert.equal(route.path, '/api/qode/skills/check');
  assert.deepEqual(route.methods, ['POST']);
  const listed = await ctx.qodeSkillPreflight.list({agent});
  assert.equal(definitionsLoaded, 0, 'Listing must not preload definitions or check prerequisites');
  assert.equal(listed.schema, 'qode.skill-list');
  assert.equal(listed.coverage.definitions_loaded, false);
  assert.equal(listed.coverage.prerequisites, 'unchecked');
  assert.equal(listed.skills[0].invocation.modelInvocable, false);
  assert.equal(listed.skills[0].prerequisites, 'unchecked');
  assert.ok(!JSON.stringify(listed).includes('NO_MODEL_INPUT'));
  assert.ok(!JSON.stringify(listed).includes('qode_preflight'));
  assert.equal(listed.skills[0].name, 'sample');
  const oversized = listObservation({complete: false, skills: Array.from({length: 130}, (_, index) =>
    ({...declaration, name: 'sample-' + index, description: 'x'.repeat(2000)}))});
  assert.equal(oversized.skills.length, 128);
  assert.equal(oversized.skills[0].description.length, 1000);
  assert.equal(oversized.discovered_count, 130);
  assert.equal(oversized.truncated, true);
  assert.throws(() => listObservation({skills: [], complete: true}, {limit: 129}), /128/);
  const result = await ctx.qodeSkillPreflight.check('sample', {agent});
  assert.equal(options.scope, agent);
  assert.equal(options.cwd, temporary);
  assert.equal(result.schema, 'qode.skill-preflight');
  assert.equal(result.coverage.model_requests, 0);
  assert.equal(result.coverage.skill_scripts_executed, false);
  assert.equal(result.skill.invocation.modelInvocable, false);
  assert.deepEqual(result.checks.filter(row => row.kind === 'tools').map(row => row.status),
    ['available', 'deferred', 'missing']);
  assert.ok(!JSON.stringify(result).includes('NO_MODEL_INPUT'));
  const request = body => new Request('http://fixture.test/api/qode/skills/check',
    {method: 'POST', headers: {'content-type': 'application/json'}, body: JSON.stringify(body)});
  const response = await route.fetch(request({name: 'sample', session_id: 'session-a'}));
  assert.equal(response.status, 200);
  assert.deepEqual(await response.json(), result);
  assert.equal(response.headers.get('cache-control'), 'no-store');
  const listResponse = await listRoute.fetch(request({session_id: 'session-a'}));
  assert.equal(listResponse.status, 200);
  assert.deepEqual(await listResponse.json(), listed);
  assert.equal((await listRoute.fetch(request({name: 'sample', session_id: 'session-a'}))).status, 400);
  assert.equal((await listRoute.fetch(request({session_id: 'session-missing'}))).status, 409);
  assert.equal((await route.fetch(new Request('http://fixture.test', {method: 'POST', body: '{}'}))).status, 415);
  assert.equal((await route.fetch(request({name: '../sample', session_id: 'session-a'}))).status, 400);
  assert.equal((await route.fetch(request({name: 'sample', session_id: 'session-missing'}))).status, 409);
  assert.equal((await route.fetch(request({name: 'sample', session_id: 'session-a', unexpected: true}))).status, 400);
  assert.equal((await route.fetch(request({name: 'sample', session_id: 'session-a', report_path: '\u0000'}))).status, 400);
  agent.session.header.origin = 'subagent';
  await assert.rejects(ctx.qodeSkillPreflight.check('sample', {agent}), /ordinary/);
  await assert.rejects(ctx.qodeSkillPreflight.list({agent}), /ordinary/);
  delete agent.session.header.origin;
  const controller = new AbortController(); controller.abort(new Error('fixture aborted'));
  await assert.rejects(ctx.qodeSkillPreflight.check('sample', {agent, signal: controller.signal}), /aborted/);
  await assert.rejects(ctx.qodeSkillPreflight.list({agent, signal: controller.signal}), /aborted/);
  const absent = await ctx.qodeSkillPreflight.check('absent', {agent});
  assert.equal(absent.status, 'not-found');
  await disposed();
  await assert.rejects(ctx.qodeSkillPreflight.check('sample', {agent}), /closed/);
  const bridge = createBridge(config);
  await bridge.close();
  assert.throws(() => bridge.call({}), /closed/);
  console.log('Skill inspection uses native registry selection and authenticated Connection registration without execution.');
} finally { await disposed?.(); await rm(temporary, {recursive: true, force: true}); }
