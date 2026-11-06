import assert from 'node:assert/strict';
import {availableGroups, discoveryText} from '../scripts/deepseek_runtime/tool-discovery/catalog.mjs';
import {searchCatalog} from '../scripts/deepseek_runtime/tool-discovery/search.mjs';
const tools = ['read', 'edit', 'write', 'glob', 'grep', 'bash', 'working_directory', 'job_list', 'job_output', 'job_kill',
  'web_search', 'web_fetch', 'browser', 'read_image'].map(name => ({name, description: ''}));
const available = availableGroups(tools, [], 'compact');
assert.match(discoveryText(tools, []), /For edits, discover missing edit\/write tools.*query: "edit files"/);
assert.match(discoveryText(tools, []), /For commands, discover missing bash.*query: "bash"/);
assert.match(discoveryText(tools, []), /Loading grants no permissions/);
for (const query of ['edit files and run tests', 'replace text and execute commands']) {
  assert.deepEqual(new Set(searchCatalog(tools, query, available).groups), new Set(['files', 'shell']), query);
}
for (const [query, wanted] of [['web_fetch edit', ['web_fetch', 'edit']],
  ['read_image browser', ['read_image', 'browser']], ['write code and inspect browser', ['write', 'browser']]]) {
  const result = searchCatalog(tools, query, available);
  for (const name of wanted) assert(result.matches.some(tool => tool.name === name), query + ': ' + name);
  assert(result.groups.length <= 2);
}
console.log('Mixed capability search checks passed');
