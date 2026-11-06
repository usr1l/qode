import assert from 'node:assert/strict';
import {availableGroups, discoveryText, selectCatalog, PRESENT_GUIDANCE} from '../scripts/deepseek_runtime/tool-discovery/catalog.mjs';
const assembly = {tools: ['bash', 'read', 'job_kill', 'skill', 'browser', 'web_search', 'web_fetch', 'get_goal', 'workflow',
  'schedule_list', 'custom_tool'].map(name => ({name})), sections: ['policy', 'agent-instructions', 'qode-browser',
  'qode-web-research', 'tool:goal', 'tool:workflow', 'tool:web_search', 'tool:web_fetch'].map(name => ({name, text: name}))};
assert.deepEqual(availableGroups(assembly.tools), ['coding', 'browsing', 'goals', 'delegation', 'scheduling']);
const core = selectCatalog(assembly, []);
assert.deepEqual(core.tools.map(tool => tool.name), ['read', 'skill', 'web_search', 'web_fetch', 'custom_tool']);
assert.deepEqual(core.sections.map(section => section.name), ['policy', 'agent-instructions', 'qode-web-research', 'tool:web_search', 'tool:web_fetch']);
const browsing = selectCatalog(assembly, ['browsing']);
assert(browsing.tools.some(tool => tool.name === 'browser'));
assert(!browsing.tools.some(tool => tool.name === 'workflow'));
assert(browsing.sections.some(section => section.name === 'qode-browser'));
assert.equal(assembly.tools.length, 11, 'Projection must not mutate the registry');
assert.match(discoveryText(assembly.tools, ['browsing']), /browsing \(loaded\)/);
assert(!discoveryText([{name: 'read'}], []).includes('scheduling:'));
const webPrompt = {tools: [{name: 'present'}, {name: 'read'}], sections: [
  {name: 'ui:deliverable-file-references', text: 'Required file links. ' + PRESENT_GUIDANCE + 'More link guidance.'},
  {name: 'plan:policy', text: 'Required active plan restrictions.'}]};
assert.equal(selectCatalog(webPrompt, []).sections[0].text, 'Required file links. More link guidance.');
assert.equal(selectCatalog(webPrompt, ['presentation']).sections[0].text, webPrompt.sections[0].text);
assert.equal(selectCatalog(webPrompt, []).sections[1].text, 'Required active plan restrictions.');
const {searchCatalog} = await import('../scripts/deepseek_runtime/tool-discovery/search.mjs');
assert.deepEqual(searchCatalog(assembly.tools, 'run tests').groups, ['coding']);
assert.deepEqual(searchCatalog(assembly.tools, 'bash').groups, ['coding']);
assert.deepEqual(searchCatalog(assembly.tools, 'read').groups, []);
assert.deepEqual(searchCatalog(assembly.tools, 'search web').groups, []);
assert.equal(searchCatalog(assembly.tools, 'search web').matches[0].name, 'web_search');
assert.equal(searchCatalog(assembly.tools, 'search web').matches[0].already_available, true);
assert.equal(searchCatalog(assembly.tools, 'custom_tool').matches[0].name, 'custom_tool');
assert.deepEqual(searchCatalog(assembly.tools, 'click website forms').groups, ['browsing']);
assert.deepEqual(searchCatalog(assembly.tools, 'schedule reminders').groups, ['scheduling']);
assert.deepEqual(searchCatalog(assembly.tools, 'no-such-capability-xyz').matches, []);
assert.deepEqual(searchCatalog(assembly.tools, 'tools please').groups, []);
assert.throws(() => searchCatalog(assembly.tools, ''), /non-empty/);
assert.throws(() => searchCatalog(assembly.tools, 'x'.repeat(257)), /256/);
assert.deepEqual(selectCatalog(assembly, ['coding']).tools.map(t => t.name),
  ['bash', 'read', 'job_kill', 'skill', 'web_search', 'web_fetch', 'custom_tool']);
const compactAssembly = {tools: ['read', 'bash', 'edit', 'write', 'glob', 'grep', 'working_directory', 'job_list', 'job_output', 'job_kill']
  .map(name => ({name})), sections: ['tool:bash', 'tool:edit', 'tool:write', 'tool:glob', 'tool:grep', 'tool:jobs', 'policy']
  .map(name => ({name, text: name}))};
const compactGroups = availableGroups(compactAssembly.tools, [], 'compact');
assert.deepEqual(compactGroups, ['files', 'shell']);
assert.deepEqual(searchCatalog(compactAssembly.tools, 'edit files', compactGroups).groups, ['files']);
assert.deepEqual(searchCatalog(compactAssembly.tools, 'run tests', compactGroups).groups, ['shell']);
assert.deepEqual(selectCatalog(compactAssembly, ['files']).tools.map(tool => tool.name), ['read', 'edit', 'write', 'glob', 'grep']);
assert.deepEqual(selectCatalog(compactAssembly, ['files']).sections.map(section => section.name),
  ['tool:edit', 'tool:write', 'tool:glob', 'tool:grep', 'policy']);
assert.deepEqual(selectCatalog(compactAssembly, ['shell']).sections.map(section => section.name), ['tool:bash', 'tool:jobs', 'policy']);
assert.deepEqual(selectCatalog(compactAssembly, ['files', 'shell']), selectCatalog(compactAssembly, ['coding']));
assert.match(discoveryText(compactAssembly.tools, ['coding'], [], 'compact'), /files \(loaded\), shell \(loaded\)/);
console.log('Tool discovery catalog and search checks passed');

const {selectSkillCatalog, NATIVE_SKILL_DESCRIPTION} = await import('../scripts/deepseek_runtime/tool-discovery/skills.mjs');
const nativeSkill = {name: 'skill', description: NATIVE_SKILL_DESCRIPTION};
const skillAssembly = {tools: [{name: 'read'}, nativeSkill], sections: [{name: 'required', text: 'Preserve approvals.'}]};
const skillContext = {agent: {}, signal: new AbortController().signal};
let snapshot = {complete: true, skills: []};
const skillServices = {skills: {snapshot: async options => {
  assert.equal(options.scope, skillContext.agent);
  assert.equal(options.cwd, '/fixture');
  assert.equal(options.signal, skillContext.signal);
  return snapshot;
}}, workingDirectory: {ensure: async () => '/fixture'}};
const skillCtx = {get: name => skillServices[name]};
assert.deepEqual((await selectSkillCatalog(skillCtx, skillAssembly, skillContext)).tools, [{name: 'read'}]);
snapshot = {complete: false, skills: []};
assert.equal(await selectSkillCatalog(skillCtx, skillAssembly, skillContext), skillAssembly);
snapshot = {complete: true, skills: [{invocation: {modelInvocable: true}}]};
const withSkill = await selectSkillCatalog(skillCtx, skillAssembly, skillContext);
assert.match(withSkill.tools[1].description, /exact name.*search_tools/);
assert.equal(withSkill.sections, skillAssembly.sections);
assert.equal(nativeSkill.description, NATIVE_SKILL_DESCRIPTION);
snapshot = {complete: true, skills: [{invocation: {modelInvocable: false}}]};
assert.equal((await selectSkillCatalog(skillCtx, skillAssembly, skillContext)).tools.length, 1);
const customSkill = {...skillAssembly, tools: [{name: 'skill', description: 'Custom skill dispatcher.'}]};
assert.equal(await selectSkillCatalog(skillCtx, customSkill, skillContext), customSkill);
assert.equal(await selectSkillCatalog({get: () => undefined}, skillAssembly, skillContext), skillAssembly);
const cancelled = new AbortController(); cancelled.abort();
await assert.rejects(selectSkillCatalog({get: name => name === 'skills' ? {snapshot: async () => snapshot}
  : {ensure: async () => '/fixture'}}, skillAssembly, {...skillContext, signal: cancelled.signal}), /abort/i);

const {HARNESS_SOURCE, WEB_SURFACE} = await import('../scripts/deepseek_runtime/tool-discovery/harness-development.mjs');
const harnessAssembly = {tools: [{name: 'read'}], sections: [
  {name: 'harness:source', text: HARNESS_SOURCE}, {name: 'app:web-surface', text: WEB_SURFACE},
  {name: 'required', text: 'Preserve native permissions and workspace instructions.'}],
  contexts: [{name: 'harness:source', text: '/private/runtime'}, {name: 'app:web-surface', text: 'http://private/'}]};
const compactHarness = selectCatalog(harnessAssembly, []);
assert.deepEqual(availableGroups(harnessAssembly.tools, harnessAssembly.sections), ['harness_development']);
assert.equal(compactHarness.contexts, harnessAssembly.contexts);
assert.equal(compactHarness.sections[2], harnessAssembly.sections[2]);
assert.match(compactHarness.sections[0].text, /working directory.*pwd/);
assert.match(compactHarness.sections[1].text, /No implicit DOM.*Do not start a replacement server unless the user asks/);
assert.match(compactHarness.sections[1].text, /load_tools.*harness_development/);
assert(!JSON.stringify(compactHarness.sections).includes('pnpm run dev:web'));
assert.deepEqual(selectCatalog(harnessAssembly, ['harness_development']), harnessAssembly);
const futureHarness = {...harnessAssembly, sections: [...harnessAssembly.sections.slice(0, 1),
  {name: 'app:web-surface', text: WEB_SURFACE + ' Future native requirements.'}]};
assert.deepEqual(selectCatalog(futureHarness, []).sections, futureHarness.sections);
assert.deepEqual(availableGroups(futureHarness.tools, futureHarness.sections), []);
const legacyHarness = {...harnessAssembly, sections: [{name: 'harness:source', text: 'The DeepSeek Harness implementation checkout is at /legacy.'}]};
assert.deepEqual(selectCatalog(legacyHarness, []).sections, legacyHarness.sections);
const instructionsSearch = searchCatalog(harnessAssembly.tools, 'harness GUI', ['harness_development']);
assert.deepEqual(instructionsSearch.groups, ['harness_development']);
assert.equal(instructionsSearch.matches[0].kind, 'instructions');
assert.deepEqual(searchCatalog(harnessAssembly.tools, 'harness GUI').matches, []);
for (const query of ['inspect code', 'build web application', 'read instructions']) {
  assert.deepEqual(searchCatalog(harnessAssembly.tools, query, ['harness_development']).groups, []);
}
const {nearbyTool} = await import('../scripts/deepseek_runtime/tool-discovery/aliases.mjs');
const searchTools = ['edit', 'write', 'grep', 'glob', 'bash', 'browser', 'web_search', 'web_fetch', 'exit_plan_mode', 'todo_write']
  .map(name => ({name, description: ''}));
for (const [query, name] of [['replace text', 'edit'], ['find a symbol', 'grep'], ['look up current news', 'web_search'],
  ['get page contents', 'web_fetch'], ['edti', 'edit'], ['grepp', 'grep'], ['brwoser', 'browser']]) {
  assert(searchCatalog(searchTools, query).matches.some(tool => tool.name === name), query);
}
assert.deepEqual(searchCatalog(searchTools, 'write code and inspect browser').groups, ['coding', 'browsing']);
assert.deepEqual(searchCatalog(searchTools, 'exit').groups, ['planning'], 'Lexical matches precede typo correction');
assert.equal(nearbyTool([{name: 'read'}, {name: 'road'}], 'reed')?.name, 'read');
assert.equal(nearbyTool([{name: 'read'}, {name: 'reed'}], 'reid'), undefined, 'Ambiguous typos remain unresolved');
assert.equal(nearbyTool(searchTools, 'ed'), undefined, 'Very short names are not corrected');
assert.equal(nearbyTool(searchTools, 'please edti this'), undefined, 'Task prose is not rewritten');
assert.deepEqual(searchCatalog([...searchTools, {name: 'edti', description: 'A custom exact name.'}], 'edti').matches,
  [{name: 'edti', description: 'A custom exact name.'}], 'Exact custom names take priority');
assert.deepEqual(searchCatalog(searchTools, 'load_tool').matches, [], 'Discovery tools cannot recurse through typo correction');
const {customToolCatalog} = await import('./fixtures/custom_tool_catalog.mjs');
const customTools = customToolCatalog();
const largeCatalog = {tools: [{name: 'read'}, ...customTools], sections: [{name: 'required', text: 'Keep native permissions.'}]};
const largeProjection = selectCatalog(largeCatalog, []);
assert.deepEqual(largeProjection, largeCatalog, 'Unknown schemas and required policy stay eager and intact');
assert(Buffer.byteLength(JSON.stringify(customTools)) > 200000, 'Fixture must exercise a large schema set');
assert.deepEqual(searchCatalog(largeProjection.tools, 'fixture_custom_042').matches,
  [{name: customTools[42].name, description: customTools[42].description.slice(0, 180)}]);
const lateTool = {name: 'fixture_later', description: 'New custom registration.'};
assert(selectCatalog({...largeCatalog, tools: [...largeCatalog.tools, lateTool]}, []).tools.includes(lateTool));
assert(!selectCatalog({...largeCatalog, tools: largeCatalog.tools.filter(tool => tool !== customTools[42])}, [])
  .tools.some(tool => tool.name === customTools[42].name));

const {RetrievalBudget, retrievalKey, retrievalFailed} = await import('../scripts/deepseek_runtime/retrieval-policy/policy.mjs');
assert.equal(retrievalKey('bash', {command: 'python3 -m unittest'}), null);
assert.equal(retrievalKey('bash', null), null);
assert.equal(retrievalKey('bash', {command: 'printf "curl https://example.test"'}), null);
assert(retrievalKey('bash', {command: 'curl -s https://example.test | head -n 10'}));
assert(retrievalKey('bash', {command: 'python3 -c "import requests; print(requests.get(\'https://example.test\').text)"'}));
assert.equal(retrievalKey('browser', {action: 'status'}), null);
assert.equal(retrievalKey('browser', {action: 'click', pageId: 'page', ref: 'ref'}), null);
assert(retrievalKey('web_search', {queries: ['basketball today', 'NBA schedule']}));
assert.equal(retrievalKey('web_search', {queries: ['basketball today', 'NBA schedule']}),
  retrievalKey('web_search', {queries: [' NBA schedule ', 'basketball today', 'basketball today']}));
assert.equal(retrievalKey('bash', {command: 'curl https://example.test', description: 'first'}),
  retrievalKey('bash', {command: 'curl https://example.test', description: 'changed'}));
const repeat = new RetrievalBudget();
assert.equal(repeat.begin('same'), ''); assert.equal(repeat.begin('same'), '');
assert.match(repeat.begin('same'), /three times/);
const total = new RetrievalBudget();
for (let i = 0; i < 12; i++) assert.equal(total.begin(String(i)), '');
assert.match(total.begin('last'), /12 retrieval/);
assert(retrievalFailed({value: {exitCode: 1}, content: []}));
assert(retrievalFailed({value: {httpStatus: 403}, content: []}));
assert(retrievalFailed({value: {statusCode: 404}, content: []}));
assert(retrievalFailed({value: {sources: []}, content: []}));
assert(!retrievalFailed({value: {sources: [], content: 'A search summary.'}, content: []}));
assert(retrievalFailed({content: [{type: 'text', text: '<html><title>Access Denied</title></html>'}]}));
assert(!retrievalFailed({content: [{type: 'text', text: 'Documentation explaining Access Denied and 404 errors.'}]}));
const failures = new RetrievalBudget(), bad = {isError: true}, good = {isError: false};
failures.settle(bad); failures.settle(bad); failures.settle(good);
assert.equal(failures.failures, 0);
failures.settle(bad); failures.settle(bad); failures.settle(bad);
assert.match(failures.reason, /Three consecutive/);
