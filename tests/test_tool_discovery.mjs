import assert from 'node:assert/strict';
import {availableGroups, discoveryText, selectCatalog} from '../scripts/deepseek_runtime/tool-discovery/catalog.mjs';
const assembly = {tools: ['bash', 'read', 'job_kill', 'skill', 'browser', 'web_search', 'web_fetch', 'get_goal', 'workflow',
  'schedule_list', 'custom_tool'].map(name => ({name})), sections: ['policy', 'agent-instructions', 'qode-browser',
  'qode-web-research', 'tool:goal', 'tool:workflow', 'tool:web_search', 'tool:web_fetch'].map(name => ({name, text: name}))};
assert.deepEqual(availableGroups(assembly.tools), ['browsing', 'goals', 'delegation', 'scheduling']);
const core = selectCatalog(assembly, []);
assert.deepEqual(core.tools.map(tool => tool.name), ['bash', 'read', 'job_kill', 'skill', 'web_search', 'web_fetch', 'custom_tool']);
assert.deepEqual(core.sections.map(section => section.name), ['policy', 'agent-instructions', 'qode-web-research', 'tool:web_search', 'tool:web_fetch']);
const browsing = selectCatalog(assembly, ['browsing']);
assert(browsing.tools.some(tool => tool.name === 'browser'));
assert(!browsing.tools.some(tool => tool.name === 'workflow'));
assert(browsing.sections.some(section => section.name === 'qode-browser'));
assert.equal(assembly.tools.length, 11, 'Projection must not mutate the registry');
assert.match(discoveryText(assembly.tools, ['browsing']), /browsing \(loaded\)/);
assert(!discoveryText([{name: 'read'}], []).includes('scheduling:'));
console.log('Tool discovery catalog checks passed');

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
