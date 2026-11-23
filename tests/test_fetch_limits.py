"""Bounded native HTTP bodies, with optional installed-runtime checks only."""

import json
import os
from pathlib import Path
import subprocess
import unittest
from unittest.mock import patch

from local_harness.config import RuntimeConfig
from local_harness.deepseek_launch import launch_patch
from local_harness.deepseek_runtime import patch_runtime
from local_harness.executables import default_deepseek_executable, linux_node
from local_harness.model_catalog import HarnessModelCatalog
from test_deepseek import fixture_manager
import test_tool_discovery as discovery_fixture


class FetchLimitCompositionTests(unittest.TestCase):
    def test_terminal_and_web_share_only_the_bounded_body_override(self):
        config = RuntimeConfig(model='fixture')
        catalog = HarnessModelCatalog(config, fixture_manager(config).inventory(config.model))
        for web in (False, True):
            with self.subTest(web=web):
                rows = launch_patch(config, 'http://127.0.0.1:123/v1', web=web, catalog=catalog)
                http = [row for row in rows if row.get('id') == 'web-fetch-http']
                self.assertEqual(http, [{'id': 'web-fetch-http', 'config': {'maxBodyChars': 200000}}])
                provider = next(row for row in rows if row.get('id') == 'web')
                self.assertEqual(provider['config']['fetchProvider'], 'qode-fragment-http')


# The real provider reads an actual loopback response here. Its public-network
# transport stays untouched; readBody is the exact post-transport decoder/cap.
NATIVE_HTTP_CHECK = r"""
import assert from 'node:assert/strict';
import http from 'node:http';
import {createRequire} from 'node:module';
import {pathToFileURL} from 'node:url';
const require = createRequire(process.argv[1]);
const native = await import(pathToFileURL(require.resolve('@deepseek-ai/dsh-web-fetch-http')));
const tool = await import(pathToFileURL(require.resolve('@deepseek-ai/dsh-tool-web')));
assert.equal(require('@deepseek-ai/dsh-web-fetch-http/package.json').version, '0.2.1-rc.5');
const expected = Array.from({length:7}, (_,i) => ({id:String(i+1),away:`Away ${i+1}`,
  home:`Home ${i+1}`,awayScore:90+i,homeScore:100+i,status:'Final'}));
const document = {date:'2026-11-08',events:expected.slice(0,5),padding:'x'.repeat(110000),
  remainingEvents:expected.slice(5),tail:'ALL_SEVEN_SOURCE_TAIL'};
const body = JSON.stringify(document);
assert.ok(body.length > 100000 && body.length < 200000);
const server = http.createServer((_request,response) => {
  response.setHeader('content-type','application/json; charset=utf-8'); response.end(body);
});
await new Promise(resolve => server.listen(0,'127.0.0.1',resolve));
const url = `http://127.0.0.1:${server.address().port}/scoreboard`;
try {
  const configured = native.Config(JSON.parse(process.argv[2]));
  let provider;
  native.apply({web:{registerFetchProvider(value){provider=value;}}},configured);
  assert.equal(provider.id,'http');
  assert.equal(provider.limits.maxBodyChars,200000);
  assert.equal(provider.limits.maxResponseBytes,5000000);
  assert.equal(provider.limits.maxRedirects,5);
  assert.equal(provider.limits.timeoutMs,30000);
  const canonical = await provider.readBody(await fetch(url),new URL(url),new AbortController().signal);
  assert.equal(canonical.statusCode,200);
  assert.equal(canonical.body.kind,'text');
  assert.equal(canonical.body.content,body);
  assert.equal(canonical.truncated,false);
  const parsed = JSON.parse(canonical.body.content);
  assert.deepEqual([...parsed.events,...parsed.remainingEvents],expected);
  assert.equal(parsed.tail,'ALL_SEVEN_SOURCE_TAIL');
  const preserved = JSON.stringify(canonical);
  const formatted = tool.formatFetchOutput(canonical,tool.DEFAULT_FETCH_MAX_OUTPUT_CHARS);
  assert.ok(formatted.includes('ALL_SEVEN_SOURCE_TAIL'));
  assert.ok(formatted.includes('Home 7'));
  assert.equal(JSON.stringify(canonical),preserved);
  const csv = 'date,value\n2026-08-01,531.09\n2026-08-02,\n';
  const tabular = await provider.readBody(new Response(csv, {headers:{'content-type':'application/csv; charset=utf-8'}}),
    new URL(url), new AbortController().signal);
  assert.equal(tabular.body.kind, 'text');
  assert.equal(tabular.body.content, csv);
  assert.ok(tool.formatFetchOutput(tabular,tool.DEFAULT_FETCH_MAX_OUTPUT_CHARS).includes(csv.trimEnd()));
  const binary = new Response('not a supported source', {headers:{'content-type':'application/octet-stream'}});
  await assert.rejects(provider.readBody(binary,new URL(url),new AbortController().signal),
    error => error.code === 'WEB_UNSUPPORTED_CONTENT_TYPE');
  const old = new native.HttpFetchProvider({...provider.limits,maxBodyChars:100000});
  const cut = await old.readBody(await fetch(url),new URL(url),new AbortController().signal);
  assert.equal(cut.truncated,true);
  assert.equal(cut.body.content.length,100000);
  assert.throws(() => JSON.parse(cut.body.content));
  assert.ok(!cut.body.content.includes('ALL_SEVEN_SOURCE_TAIL'));
  const over = new Response('x'.repeat(200001),{headers:{'content-type':'text/plain'}});
  const bounded = await provider.readBody(over,new URL(url),new AbortController().signal);
  assert.equal(bounded.truncated,true);
  assert.equal(bounded.body.content.length,200000);
  const excessive = new Response('small',{headers:{'content-type':'text/plain','content-length':'5000001'}});
  await assert.rejects(provider.readBody(excessive,new URL(url),new AbortController().signal),
    error => error.code === 'WEB_FETCH_TOO_LARGE');
  await assert.rejects(provider.fetch({url},new AbortController().signal),
    error => error.code === 'WEB_BLOCKED_URL');
  await assert.rejects(provider.fetch({url},AbortSignal.abort()),
    error => error.code === 'WEB_ABORTED');
} finally {
  server.closeAllConnections();
  await new Promise(resolve => server.close(resolve));
}
console.log('Native body, tail, formatter, byte cap, SSRF and cancellation checks passed');
"""


@unittest.skipUnless(os.environ.get('QODE_TEST_DEEPSEEK') == '1', 'requires installed native runtime')
class NativeFetchLimitTests(unittest.TestCase):
    def test_native_schema_and_controlled_http_preserve_all_seven_source_tail(self):
        root = patch_runtime(default_deepseek_executable(), apply=False)
        subprocess.run([linux_node(), '--input-type=module', '-e', NATIVE_HTTP_CHECK,
                        str(root / '@deepseek-ai/dsh/package.json'), json.dumps({'maxBodyChars': 200000})],
                       check=True, capture_output=True, text=True, timeout=20)

    def test_actual_headless_mount_has_the_configured_limit(self):
        patch_runtime(default_deepseek_executable(), apply=False)
        fixture = discovery_fixture.NativeToolDiscoveryTests('runTest')
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        probe = fixture.root / 'http-limits.mjs'
        result = fixture.root / 'http-limits.json'
        probe.write_text("import {writeFileSync} from 'node:fs';\n"
            "export const inject=['web'];\n"
            "export function apply(ctx,config){ctx.on('agent/pre-step',(_request,next)=>{"
            "const provider=ctx.web.fetchProviders.get('http');"
            "if(!provider)throw Error('Native HTTP provider missing');"
            "writeFileSync(config.path,JSON.stringify(provider.limits));return next();});}\n")
        def overlay(*args, **kwargs):
            return launch_patch(*args, **kwargs) + [{'insert': [
                {'id': 'fixture-http-limits', 'name': str(probe), 'config': {'path': str(result)}}]}]
        with patch('test_tool_discovery.launch_patch', side_effect=overlay):
            fixture.run_turn(prompt='Reply DISCOVERY_DONE without tools.')
        self.assertEqual(json.loads(result.read_text())['maxBodyChars'], 200000)
        self.assertEqual(len(fixture.requests), 1)

    @unittest.skipUnless(os.environ.get('QODE_TEST_BROWSER') == '1', 'requires isolated native web browser')
    def test_standard_web_mount_accepts_shared_http_limit(self):
        patch_runtime(default_deepseek_executable(), apply=False)
        from test_web_images import run_web
        fixture = discovery_fixture.NativeToolDiscoveryTests('runTest')
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        run_web(fixture, False, prompt='Reply DISCOVERY_DONE without tools.')
        self.assertEqual(len(fixture.requests), 1)


if __name__ == '__main__':
    unittest.main()
