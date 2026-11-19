import assert from 'node:assert/strict';
import {availableGroups, discoveryText, selectCatalog, resolveToolPolicy, AUTO_TOOLS, PRESENT_GUIDANCE} from '../scripts/deepseek_runtime/tool-discovery/catalog.mjs';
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
const autoPolicy = resolveToolPolicy({tool_catalog: 'auto'});
const auto = selectCatalog({...assembly, sections: [...assembly.sections,
  {name: 'tool:bash', text: 'Command rules'}, {name: 'tool:jobs', text: 'Jobs'}]}, [], autoPolicy);
assert(auto.tools.some(tool => tool.name === 'bash'));
assert(!auto.tools.some(tool => tool.name === 'job_kill'));
assert(!auto.tools.some(tool => tool.name === 'browser'));
assert(auto.sections.some(section => section.name === 'tool:bash'));
assert(!auto.sections.some(section => section.name === 'tool:jobs'));
assert(auto.sections.some(section => section.name === 'policy'));
assert.match(discoveryText(assembly.tools, [], autoPolicy), /Tool policy: Auto/);
assert.equal(resolveToolPolicy().policy, 'general', 'Absent policy preserves established chats');
assert.equal(resolveToolPolicy({tool_catalog: 'coding'}).default_groups[0], 'coding');
assert.equal(resolveToolPolicy({tool_catalog: 'auto', tool_loading: 'eager'}).policy, 'all');
assert.deepEqual(searchCatalog(assembly.tools, 'bash', {visible_tools: AUTO_TOOLS}).groups, []);
assert.equal(searchCatalog(assembly.tools, 'bash', {visible_tools: AUTO_TOOLS}).matches[0].already_available, true);
assert.throws(() => resolveToolPolicy({tool_catalog: 'unknown'}), /Unknown/);
assert.throws(() => resolveToolPolicy({tool_loading: 'unknown'}), /Unknown/);
console.log('Tool discovery catalog and search checks passed');

const {RetrievalFeedback, retrievalKey, retrievalFailed, savedPageSearchFeedback} = await import('../scripts/deepseek_runtime/retrieval-policy/policy.mjs');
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
assert(retrievalFailed({value: {exitCode: 1}, content: []}));
assert(retrievalFailed({value: {httpStatus: 403}, content: []}));
assert(retrievalFailed({value: {statusCode: 404}, content: []}));
assert(retrievalFailed({value: {sources: []}, content: []}));
assert(!retrievalFailed({value: {sources: [], content: 'A search summary.'}, content: []}));
assert(retrievalFailed({content: [{type: 'text', text: '<html><title>Access Denied</title></html>'}]}));
assert(!retrievalFailed({content: [{type: 'text', text: 'Documentation explaining Access Denied and 404 errors.'}]}));
const feedback = new RetrievalFeedback(), bad = {isError: true}, good = {isError: false};
for (let index = 0; index < 100; index++) assert.equal(feedback.observe(String(index), good), undefined);
assert.match(feedback.observe('99', good), /already ran/);
assert.equal(feedback.observe('one', bad), undefined);
assert.match(feedback.observe('two', bad), /last two/);
assert.match(feedback.observe('one', bad), /failed again/);
assert.equal(feedback.observe('one', good), undefined);
assert.equal(feedback.observe('new-failure', bad), undefined);
const a = {url: 'https://example.test/a'}, b = {url: 'https://example.test/b'};
assert.equal(feedback.observe('search A', {value: {sources: [a, b]}}), undefined);
assert.match(feedback.observe('search B', {value: {sources: [b, a]}}), /same set of source URLs/);
assert.equal(feedback.observe('search C', {value: {sources: [b]}}), undefined);

const savedPage = '/tmp/dsh-spill-example/session-0a1b/2345-web_fetch.txt';
const shellSearch = {command: `grep -i "annual update" '${savedPage}' | head`};
const shellText = text => ({value: {exitCode: 0}, content: [{type: 'text', text}]});
assert.match(savedPageSearchFeedback('bash', shellSearch, shellText('(no output)')), /native read tool/);
assert.match(savedPageSearchFeedback('bash', shellSearch, shellText(`[stderr] grep: ${savedPage}: No such file or directory`)), /file_path/);
assert.equal(savedPageSearchFeedback('bash', shellSearch, shellText('The report schedules the annual update.')), undefined);
assert.equal(savedPageSearchFeedback('bash', {command: 'grep "revision" notes.txt'}, shellText('(no output)')), undefined);
assert.equal(savedPageSearchFeedback('web_fetch', shellSearch, shellText('(no output)')), undefined);
assert.equal(savedPageSearchFeedback('bash', shellSearch, {...shellText(''), isError: true}), undefined);
