import assert from 'node:assert/strict';
import fs from 'node:fs/promises';
import os from 'node:os';
import path from 'node:path';
import {fileURLToPath} from 'node:url';
import {apply} from '../scripts/deepseek_runtime/web-search/index.mjs';

const root = fileURLToPath(new URL('..', import.meta.url));
const config = {python: process.argv[2], helper: path.join(root, 'scripts/search_results.py')};
let provider, dispose, section;
const requests = [];
let result = {statusCode: 200, body: {kind: 'text', content: '<rss><channel><item><title>Résumé</title>'
  + '<link>https://example.test/a</link><description>Source text</description></item></channel></rss>'}, truncated: false};
const ctx = {web: {registerSearchProvider(value) { provider = value; },
  async fetch(request, signal) { requests.push({request, signal}); signal?.throwIfAborted(); return result; }},
  systemPrompt: {section(value) { section = value; }}, on(event, handler) { assert.equal(event, 'dispose'); dispose = handler; }};
apply(ctx, config);
assert(provider.available());
assert.match(section.text, /known relevant URL with web_fetch/);
assert.match(section.text, /Otherwise use web_search/);
assert.match(section.text, /copy the locator exactly and use the native read tool/);
assert.match(section.text, /Stop when the evidence meets the request/);
assert.match(section.text, /answer now in the exact format requested/);
assert.match(section.text, /identify the unsupported fact, required source or conflict/);
assert.match(section.text, /saved-file notice offers optional access/);
const signal = new AbortController().signal;
assert.equal((await provider.search({query: 'sports & url=https://other.test', maxResults: 1}, signal)).sources[0].title, 'Résumé');
const url = new URL(requests[0].request.url);
assert.equal(url.origin + url.pathname, 'https://www.bing.com/search');
assert.equal(url.searchParams.get('format'), 'rss');
assert.equal(url.searchParams.get('q'), 'sports & url=https://other.test');
assert.equal(requests[0].signal, signal);
for (const query of ['', ' ', null, 'x'.repeat(501)]) await assert.rejects(provider.search({query}), /Search query/);
assert.equal(requests.length, 1);
result = {...result, statusCode: 429};
await assert.rejects(provider.search({query: 'test'}), /HTTP 429/);
result = {...result, statusCode: 200, truncated: true};
await assert.rejects(provider.search({query: 'test'}), /size limit/);
result = {...result, truncated: false, body: {kind: 'html', content: '<html>Challenge</html>'}};
await assert.rejects(provider.search({query: 'test'}), /instead of RSS/);
const aborted = new AbortController(); aborted.abort(new Error('CANCELLED_FIXTURE'));
const count = requests.length;
await assert.rejects(provider.search({query: 'test'}, aborted.signal), /CANCELLED_FIXTURE/);
assert.equal(requests.length, count);
await dispose();
assert(!provider.available());
await assert.rejects(provider.search({query: 'test'}), /shutting down/);

apply(ctx, {...config, provider: 'purili'});
assert.equal(provider.id, 'qode-purili');
assert.throws(() => apply(ctx, {...config, provider: 'invalid'}), /Unsupported search provider/);
result = {statusCode: 200, truncated: false, body: {kind: 'text', content: JSON.stringify({results: [
  {url: 'https://example.test/p', title: 'Guide', description: 'Source description'},
]})}};
const beforePurili = requests.length;
assert.deepEqual(await provider.search({query: '  guide & url=https://other.test/  '}, signal), {
  sources: [{url: 'https://example.test/p', title: 'Guide', snippet: 'Source description'}], truncated: false,
});
assert.deepEqual(requests.at(-1), {
  request: {url: 'https://puri.li/api/search?page=1&q=guide+%26+url%3Dhttps%3A%2F%2Fother.test%2F'}, signal,
});
result = {...result, statusCode: 429};
await assert.rejects(provider.search({query: 'test'}, signal), /HTTP 429/);
assert.equal(requests.length, beforePurili + 2);
result = {...result, statusCode: 200, body: {kind: 'html', content: '<html>Challenge</html>'}};
await assert.rejects(provider.search({query: 'test'}, signal), /Purili returned invalid JSON/);
await dispose();

// Dispose must finish an owned parser, rather than leaving its process behind.
const directory = await fs.mkdtemp(path.join(os.tmpdir(), 'qode-search-'));
try {
  const marker = path.join(directory, 'started');
  const helper = path.join(directory, 'wait.py');
  await fs.writeFile(helper, 'import time\nfrom pathlib import Path\nPath(' + JSON.stringify(marker) + ').write_text("started")\ntime.sleep(10)\n');
  result = {statusCode: 200, body: {kind: 'text', content: '<rss><channel/></rss>'}, truncated: false};
  apply(ctx, {...config, helper});
  const pending = provider.search({query: 'test'}).then(() => 'unexpected success', error => error.message);
  for (let i = 0; i < 100; i++) {
    if (await fs.access(marker).then(() => true, () => false)) break;
    await new Promise(resolve => setTimeout(resolve, 20));
  }
  await fs.access(marker);
  await dispose();
  assert.notEqual(await pending, 'unexpected success');
} finally { await fs.rm(directory, {recursive: true, force: true}); }
console.log('HTTP search provider: native transport, bounded results, encoding, failures, cancellation and parser cleanup passed.');
