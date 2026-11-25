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

const {RetrievalFeedback, retrievalKey, retrievalFailed, researchFeedback} = await import('../scripts/deepseek_runtime/retrieval-policy/policy.mjs');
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

const text = text => [{type: 'text', text}];
const observe = (feedback, cwd = '/workspace') => (name, args, result, content) =>
  feedback.observeResult(name, args, result, cwd, content);
const policy = new RetrievalFeedback();
const call = observe(policy);
const bad = {isError: true, content: text('Failed')};
const good = {content: text('OK')};
const fetch = (target, result) => call('web_fetch', {url: 'https://example.test/' + target}, result)?.message;
assert.equal(fetch('one', bad), undefined);
assert.match(fetch('two', bad), /last two/);
assert.match(fetch('one', bad), /failed again/);
assert.equal(fetch('one', bad), undefined);
assert.equal(fetch('one', good), undefined);
assert.equal(fetch('one', good), undefined);
assert.equal(fetch('new-failure', bad), undefined);

const searchResult = sources => ({value: {sources, truncated: false}, content: text('Structured web results')});
const a = {url: 'https://example.test/a', snippet: 'A datum'};
const b = {url: 'https://example.test/b'};
assert.equal(call('web_search', {query: 'A'}, searchResult([a, b])), undefined);
assert.match(call('web_search', {query: 'B'}, searchResult([b, a])).message, /same source evidence/);
assert.equal(call('web_search', {query: 'B'}, searchResult([b, a])), undefined);
assert.equal(call('web_search', {query: 'C'}, searchResult([{...a, snippet: 'A new datum'}, b])), undefined);

const bashResult = (stdout, exitCode = 0, options = {}) => ({
  value: {kind: 'foreground', cwd: '/workspace', exitCode, stdout: {text: stdout, truncated: false},
    stderr: {text: '', truncated: false}, ...options}, content: text(stdout || '(no output)'),
});
const shell = (command, result, feedback = call) => feedback('bash', {command}, result ?? bashResult(''));
const command = 'cd /workspace && grep -n "marker" notes/record.txt';
const pipe = ' | head -30';
assert.equal(shell(command + pipe), undefined);
assert.equal(shell(command + ' | head -20'), undefined);
assert.equal(shell(command.replace('record', 'other') + pipe), undefined);
assert.equal(shell(command, bashResult('', 1)), undefined);
assert.match(shell(command, bashResult('', 1)).message, /same local retrieval/);
assert.match(shell(command + pipe).message, /same local retrieval/);
assert.equal(shell(command + pipe), undefined);
assert.equal(shell(command + pipe, bashResult('new evidence')), undefined);
assert.match(shell(command + pipe, bashResult('new evidence')).message, /same evidence/);
assert.equal(shell(command, bashResult('', 1, {sandbox: {denied: true}})), undefined);
assert.equal(shell(command, bashResult('', 1, {stderr: {text: 'cannot read', truncated: false}})), undefined);
const nativeSearch = (matches, pattern = 'key', path = '.') => [
  'grep', {pattern, path}, {value: {matches}, content: text('Structured grep results')},
];
assert.equal(call(...nativeSearch([], 'first', 'a.txt')), undefined);
assert.equal(observe(policy, '/other')(...nativeSearch([], 'second', 'a.txt')), undefined);
assert.equal(call(...nativeSearch([], 'first', 'b.txt')), undefined);
assert.match(call(...nativeSearch([], 'second', 'b.txt')).message, /same scope/);

const read = (path, offset, limit, lines, totalLines = offset + lines.length - 1) => ['read',
  {file_path: path, offset, limit}, {value: {path: '/workspace/' + path, offset, totalLines,
    lines: lines.map((line, i) => ({number: offset + i, text: line}))}, content: text(lines.join('\n'))}];
const data = new RetrievalFeedback();
const get = observe(data);
const letters = bashResult('a\nb\n');
assert.equal(get(...read('record.txt', 1, 2, ['a', 'b'], 3)), undefined);
assert.equal(shell('head -2 other.txt', letters, get), undefined);
assert.match(shell('cd /workspace && cat -- ./record.txt | head -n 2', letters, get).message, /record\.txt", lines 1–2/);
assert.equal(shell('head -n2 -- "record.txt"', letters, get), undefined);
assert.equal(get(...read('record.txt', 2, 2, ['b', 'c'])), undefined);
assert.equal(get(...read('record.txt', 1, 2, ['a', 'B'], 3)), undefined);
assert.equal(get(...read('record.txt', 1, 4, ['a', 'B', 'c'])), undefined);
const wide = shell('head -5 record.txt', bashResult('a\nB\nc'), get);
assert.equal(wide, undefined);
const eof = shell('cat record.txt | head -5', bashResult('a\nB\nc\n'), get);
assert.match(eof.message, /record\.txt", lines 1–3\.$/);
for (const command of ['head -2 *.txt', 'head -2 record.txt other.txt', 'cat record.txt | sed -n "1,2p"',
  'cat record.txt | head -2 | tail -1', 'head -2 "$FILE"', 'head -2 record.txt > other.txt',
  'head -2 ../record.txt', 'cd relative && head -2 record.txt', 'cd /workspace/../elsewhere && head -2 record.txt',
  'head -2 record.txt; touch extra.txt', 'head -2 record.txt\n', 'head -2 record.txt\u00a0',
  'grep -n "$(touch extra.txt)" notes/record.txt']) {
  assert.equal(shell(command, letters, get), undefined);
  assert.equal(shell(command, letters, get), undefined);
}

const [name, args, value] = read('bad.txt', 1, 1, ['a ... (line truncated to 1 chars)'], 5);
for (const result of [value, {...value, isError: true}, {...value, meta: {truncated: true}},
  {...value, content: text('(Output capped. Showing lines 1-1. Use offset=2 to continue.)\n</content>')}]) {
  assert.equal(get(name, args, result), undefined);
  assert.equal(get(name, args, result), undefined);
}
assert.equal(get(...read('projected.txt', 1, 2, ['a', 'b']), text('Spilled preview')), undefined);
assert.equal(get(...read('projected.txt', 1, 2, ['a', 'b'])), undefined);
assert.equal(shell('head -2 clipped.txt', bashResult('a\n', 0, {stdout: {text: 'a\n', truncated: true}}), get), undefined);
assert.equal(shell('head -2 clipped.txt', bashResult('a\n', 1), get), undefined);
assert.equal(shell('head -2 clipped.txt', bashResult('a\n'), get), undefined);

const repeat = () => get(...read('record.txt', 1, 2, ['a', 'b'], 3));
assert.equal(repeat(), undefined);
assert.deepEqual(repeat().leads, []);
assert.equal(repeat(), undefined);
get(...read('lead.txt', 1, 2, ['a', 'b'], 3));
get(...nativeSearch([{path: 'lead.txt', lineNumber: 3, line: 'c'},
  {path: 'lead.txt', lineNumber: 1, line: 'a'},
  {path: 'untrusted\npath.txt', lineNumber: 17, line: 'ignored'}]));
get(...read('lead.txt', 3, 1, ['c ... (line truncated to 1 chars)'], 3));
assert.deepEqual(repeat().leads, ['"lead.txt", line 3']);
get(...nativeSearch([{path: 'new.txt', lineNumber: 17, line: 'new lead'}]));
assert.equal(repeat(), undefined);
get(...read('lead.txt', 3, 1, ['c']));
const open = get(...read('unrelated.txt', 1, 1, ['different']));
assert.equal(open, undefined);
assert.deepEqual(get(...read('unrelated.txt', 1, 1, ['different'])).leads, ['"new.txt", line 17']);

const link = 'https://example.test/report?key=secret#private';
const webRead = (url, body, statusCode = 200, truncated = false) =>
  ['web_fetch', {url}, {value: {url, statusCode, truncated, body: {kind: 'text', content: body}}, content: text(body)}];
const page = webRead(link, 'first value');
assert.equal(get(...page), undefined);
const webAdvice = get(...page);
assert(researchFeedback(webAdvice).includes('?key=secret#private'));
assert.match(webAdvice.checkpoint, /example\.test\/report", full response/);
assert(!webAdvice.checkpoint.includes('secret') && !webAdvice.checkpoint.includes('private'));
assert.equal(get(...webRead(link.replace('secret', 'another'), 'first value')), undefined);
assert.equal(get(...webRead(link, 'other value')), undefined);
for (const incomplete of [webRead(link, 'partial', 206), webRead(link, 'preview', 200, true)]) {
  assert.equal(get(...incomplete), undefined);
  assert.equal(get(...incomplete), undefined);
}
const webLeads = new RetrievalFeedback();
const webCall = observe(webLeads);
webCall('web_search', {query: 'reference'}, searchResult([a, b]));
webCall(...webRead(a.url, 'read material'));
webCall(...read('first.txt', 1, 1, ['material']));
assert.deepEqual(webCall(...read('first.txt', 1, 1, ['material'])).leads, ['"https://example.test/b"']);

const cleanTurn = new RetrievalFeedback();
assert.equal(observe(cleanTurn)(...read('record.txt', 1, 2, ['a', 'b'])), undefined);
assert.deepEqual(observe(cleanTurn)(...read('record.txt', 1, 2, ['a', 'b'])).leads, []);
for (let i = 0; i < 150; i++) {
  assert.equal(observe(cleanTurn)(...read('distinct.txt', i + 1, 1, ['fresh ' + i], 150)), undefined);
}
assert(cleanTurn.recent.size <= 64 && cleanTurn.reads.size <= 64 && cleanTurn.leads.size <= 64);
console.log('Retrieval scope, lead coverage, cooldown and projection checks passed');
