// Offline recall probe against a captured native schema list. No provider calls.
// Usage: node scripts/tool_search_probe.mjs catalog.json [baseline-search.mjs]
import {readFileSync} from 'node:fs';
import {resolve} from 'node:path';
import {pathToFileURL} from 'node:url';
import {searchCatalog} from './deepseek_runtime/tool-discovery/search.mjs';

if (!process.argv[2]) throw new Error('Pass a JSON array of native tool schemas.');
const tools = JSON.parse(readFileSync(process.argv[2], 'utf8')).map(tool => tool.function ?? tool);
if (!tools.every(tool => typeof tool.name === 'string')) throw new Error('Each tool must have a name.');
const datasets = {...JSON.parse(readFileSync(new URL('../tests/fixtures/tool_search_cases.json', import.meta.url), 'utf8')),
  exact: tools.map(tool => [tool.name, [tool.name]])};
const variants = {candidate: searchCatalog};
if (process.argv[3]) variants.baseline = (await import(pathToFileURL(resolve(process.argv[3])))).searchCatalog;
const result = {kind: 'deterministic-local-search',
  limitation: 'Manually curated development and validation queries; model behavior and latency are not measured.', variants: {}};
for (const [variant, search] of Object.entries(variants)) {
  result.variants[variant] = {};
  for (const [set, cases] of Object.entries(datasets)) {
    const rows = cases.map(([query, wanted]) => {
      const found = search(tools, query).matches.map(tool => tool.name);
      return {query, wanted, found, pass: wanted.length ? wanted.every(name => found.includes(name)) : !found.length};
    });
    result.variants[variant][set] = {cases: rows.length, passed: rows.filter(row => row.pass).length,
      negativeCases: rows.filter(row => !row.wanted.length).length,
      falsePositiveCases: rows.filter(row => !row.wanted.length && row.found.length).length,
      failures: rows.filter(row => !row.pass)};
  }
}
console.log(JSON.stringify(result, null, 2));
