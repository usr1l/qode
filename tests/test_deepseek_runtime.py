"""Version-matched private patches, with no installed runtime or user state."""

import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from local_harness.deepseek_runtime import patch_runtime
from local_harness.executables import DEEPSEEK_VERSION


class DeepSeekRuntimePatchTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.directory = Path(temporary.name)
        self.install = self.directory / 'private'
        self.root = self.install / 'node_modules'
        self.package = self.root / '@deepseek-ai/dsh/package.json'
        self.package.parent.mkdir(parents=True)
        self.package.write_text(json.dumps({'name': '@deepseek-ai/dsh', 'version': DEEPSEEK_VERSION}))
        executable = self.package.parent / 'lib/cli.js'
        executable.parent.mkdir()
        executable.write_text('// Fixture entry point.\n')
        self.executable = self.root / '.bin/dsh'
        self.executable.parent.mkdir()
        self.executable.symlink_to(executable)
        self.sources = {
            '@deepseek-ai/dsh-client-ui-chat/package.json': json.dumps({
                'name': '@deepseek-ai/dsh-client-ui-chat', 'version': DEEPSEEK_VERSION}),
            '@deepseek-ai/dsh-client-ui-chat/lib/client.js': '''
const reason = location.turn.end?.data.reason.kind;
\t\t\treturn location.turn.status === "open" || reason === "aborted" || reason === "interrupted" || reason === "error";
const reason = turnLocation?.end?.data.reason.kind;
\t\t\tconst alwaysOpen = presentation?.turnClosed === false || presentation?.hasInterleavedInput === true || reason === "aborted" || reason === "interrupted" || reason === "error";
if (reasoning(node)) pending.push({
\t\t\t\t\t\t\tkind: "node",
\t\t\t\t\t\t\tkey,
\t\t\t\t\t\t\tgroupPart: "reasoning"
\t\t\t\t\t\t});
const { expanded, toggle } = useDisclosure();
const DEFAULT_TRANSCRIPT_VIEW_MODE = "detailed";
''',
            '@deepseek-ai/dsh-time-context/lib/index.js': '''
function renderText(now, turn, step, previous, formatter, timeZone, browserContext) {
    const browserText = renderBrowserTimeZoneContext(browserContext);
    return `Time: ${formatTimestamp(now, formatter, timeZone)}`;
}
async function step({agent, turn, step, signal}, next) {
    const decision = await next();
    if (decision.kind === "reject" || signal.aborted) return decision;
\t\tconst now = Date.now();
    if (refreshIntervalMs > 0) {
        if (now - lastInjection < refreshIntervalMs) return decision;
    }
    const text = renderText(now, turn, step, previous, formatterFor(selectedTimeZone), selectedTimeZone, browser);
}
''',
            '@deepseek-ai/dsh-compaction-basic/lib/index.js': '''
function routedTarget(session) {
  const config = session.requestHeader()?.config;
  if (config === undefined || config.provider.length === 0 || config.model.length === 0) return;
  return {provider: config.provider, model: config.model};
}
function conversationTarget(agent) {
  const routed = routedTarget(agent.session);
  if (routed !== undefined) return routed;
  if (!agent.options.provider || !agent.options.model) return;
  return {provider: agent.options.provider, model: agent.options.model};
}
export class Engine {
  calls = [];
  handlers = new Map();
  ctx = {on: (name, handler) => this.handlers.set(name, handler), get: () => this.service};
  _registerAutomaticCompaction() {
    const {ctx} = this;
    ctx.on("agent/pre-step", async ({ agent, signal }, next) => {
      this.calls.push('pre-step'); return next();
    });
    ctx.on("agent/request-error", async ({ agent, failure, signal }, next) => {
      this.calls.push('request-error'); return next();
    });
  }
  compactNow(agent, signal, sourceCommandId) {
    signal.throwIfAborted(); this.calls.push('manual'); return 'native';
  }
}
''',
            '@deepseek-ai/dsh-llm-pi-ai/lib/index.js':
                'streamIdleTimeoutMs: z.number().min(Number.MIN_VALUE)\nstreamIdleTimeoutMs <= 0\n'
                'headers: requestHeaders(profile.headers)\n',
            '@deepseek-ai/dsh-timeout/lib/index.js':
                'function idleWatchdog(upstream, timeoutMs, code) {\n return timeoutMs;\n}\n',
            '@deepseek-ai/dsh-web-fetch-http/lib/index.js':
                'if (mime.startsWith("text/")) return "text";\n',
            'openai/client.mjs': 'const timeout = setTimeout(abort, ms);\n',
        }
        for relative, text in self.sources.items():
            path = self.root / relative
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text)
        private = patch('local_harness.deepseek_runtime.deepseek_install_directory', return_value=self.install)
        private.start()
        self.addCleanup(private.stop)

    def snapshot(self):
        return {name: (self.root / name).read_bytes() for name in self.sources}

    def test_matching_private_install_is_patched_once_and_read_only_check_accepts_it(self):
        self.assertEqual(patch_runtime(self.executable), self.root)
        compaction = (self.root / '@deepseek-ai/dsh-compaction-basic/lib/index.js').read_text()
        self.assertEqual(compaction.count("if (process.env.QODE_THREAD_CONTEXT === '1' && routedTarget(agent.session)?.provider === 'qode-local') return next();"), 2)
        self.assertNotIn("if (process.env.QODE_THREAD_CONTEXT === '1') return;", compaction)
        self.assertEqual(compaction.count('return settings.compactNow(this, agent, signal, sourceCommandId);'), 1)
        self.assertIn('streamIdleTimeoutMs < 0',
                      (self.root / '@deepseek-ai/dsh-llm-pi-ai/lib/index.js').read_text())
        self.assertIn("globalThis[Symbol.for('qode.diagnosticsPayload')]?.(budgeted, model)",
                      (self.root / '@deepseek-ai/dsh-llm-pi-ai/lib/index.js').read_text())
        self.assertIn('if (timeoutMs === 0)', (self.root / '@deepseek-ai/dsh-timeout/lib/index.js').read_text())
        self.assertIn('mime === "application/csv"',
                      (self.root / '@deepseek-ai/dsh-web-fetch-http/lib/index.js').read_text())
        self.assertIn('ms === 0 ? undefined', (self.root / 'openai/client.mjs').read_text())
        before = self.snapshot()
        with patch('local_harness.deepseek_runtime.atomic_write') as write:
            self.assertEqual(patch_runtime(self.executable), self.root)
            self.assertEqual(patch_runtime(self.executable, apply=False), self.root)
            write.assert_not_called()
        self.assertEqual(self.snapshot(), before)

    def test_read_only_inspection_never_installs_missing_patches(self):
        before = self.snapshot()
        with self.assertRaisesRegex(ValueError, 'needs Qode integration patches'):
            patch_runtime(self.executable, apply=False)
        self.assertEqual(self.snapshot(), before)

    def test_previous_reasoning_rows_migrate_back_to_native_process_group(self):
        path = self.root / '@deepseek-ai/dsh-client-ui-chat/lib/client.js'
        original = path.read_text()
        previous = original.replace(
            'if (reasoning(node)) pending.push({\n\t\t\t\t\t\t\tkind: "node",\n'
            '\t\t\t\t\t\t\tkey,\n\t\t\t\t\t\t\tgroupPart: "reasoning"\n\t\t\t\t\t\t});',
            'if (reasoning(node)) {\n\t\t\t\t\t\t\tflush(true);\n'
            '\t\t\t\t\t\t\temit(key, { kind: "node", key, groupPart: "reasoning" });\n\t\t\t\t\t\t}'
        ).replace('const { expanded, toggle } = useDisclosure();',
                  'const { expanded: toggled, toggle } = useDisclosure();\n\t\t\t'
                  'const showReasoning = usePresentation((policy) => policy.mode !== "compact");\n\t\t\t'
                  'const expanded = showReasoning !== toggled;')
        path.write_text(previous)
        patch_runtime(self.executable)
        result = path.read_text()
        self.assertIn('if (reasoning(node)) pending.push', result)
        self.assertIn('const { expanded, toggle } = useDisclosure();', result)
        self.assertIn('const DEFAULT_TRANSCRIPT_VIEW_MODE = "standard";', result)
        self.assertNotIn('const expanded = showReasoning !== toggled;', result)
        self.assertNotIn('reason === "aborted"', result)
        patch_runtime(self.executable, apply=False)

    def test_previous_reviewed_payload_hook_migrates_and_unknown_hooks_fail_closed(self):
        target = self.root / '@deepseek-ai/dsh-llm-pi-ai/lib/index.js'
        previous = """...options.provider === 'qode-local' && model.api === 'openai-completions'
                        && process.env.QODE_THREAD_CONTEXT === '1'
                        ? {onPayload: globalThis[Symbol.for('qode.reasoningPayload')]} : {},
                    headers: requestHeaders(profile.headers)"""
        target.write_text(self.sources['@deepseek-ai/dsh-llm-pi-ai/lib/index.js'].replace(
            'headers: requestHeaders(profile.headers)', previous))
        patch_runtime(self.executable)
        result = target.read_text()
        self.assertEqual(result.count('onPayload:'), 1)
        self.assertIn("qode.reasoningPayload", result)
        self.assertIn("qode.diagnosticsPayload", result)
        patch_runtime(self.executable, apply=False)
        target.write_text('onPayload: unreviewedCallback,\n' + self.sources['@deepseek-ai/dsh-llm-pi-ai/lib/index.js'])
        before = self.snapshot()
        with patch('local_harness.deepseek_runtime.atomic_write') as write:
            with self.assertRaisesRegex(ValueError, 'payload hook does not match'):
                patch_runtime(self.executable)
            write.assert_not_called()
        self.assertEqual(self.snapshot(), before)

    def test_external_install_is_refused_without_writing_any_dependency(self):
        before = self.snapshot()
        with patch('local_harness.deepseek_runtime.deepseek_install_directory', return_value=self.directory / 'elsewhere'):
            with patch('local_harness.deepseek_runtime.atomic_write') as write:
                with self.assertRaisesRegex(ValueError, 'private runtime'):
                    patch_runtime(self.executable)
                write.assert_not_called()
        self.assertEqual(self.snapshot(), before)

    def test_unverified_version_and_wrong_package_are_refused_without_writes(self):
        before = self.snapshot()
        for name, version, message in [('@deepseek-ai/dsh', '0.2.2', 'needs adapter verification'),
                                        ('other-package', DEEPSEEK_VERSION, 'Choose the dsh executable')]:
            with self.subTest(name=name, version=version):
                self.package.write_text(json.dumps({'name': name, 'version': version}))
                with patch('local_harness.deepseek_runtime.atomic_write') as write:
                    with self.assertRaisesRegex(ValueError, message):
                        patch_runtime(self.executable)
                    write.assert_not_called()
                self.assertEqual(self.snapshot(), before)

    def test_any_missing_or_ambiguous_source_match_prevents_all_writes(self):
        target = self.root / 'openai/client.mjs'
        for content in ('// Unknown upstream implementation.\n', self.sources['openai/client.mjs'] * 2):
            with self.subTest(content=content):
                target.write_text(content)
                before = self.snapshot()
                with patch('local_harness.deepseek_runtime.atomic_write') as write:
                    with self.assertRaisesRegex(ValueError, 'patch does not match: openai/client.mjs'):
                        patch_runtime(self.executable)
                    write.assert_not_called()
                self.assertEqual(self.snapshot(), before)

    def test_unverified_chat_package_refused_before_writes(self):
        (self.root / '@deepseek-ai/dsh-client-ui-chat/package.json').write_text(
            json.dumps({'name': '@deepseek-ai/dsh-client-ui-chat', 'version': '0.2.2'}))
        with patch('local_harness.deepseek_runtime.atomic_write') as write:
            with self.assertRaisesRegex(ValueError, 'chat renderer needs adapter verification'):
                patch_runtime(self.executable)
            write.assert_not_called()

    @unittest.skipUnless(shutil.which('node'), 'Node is unavailable')
    def test_trusted_flag_delegates_only_local_provider_hooks_and_preserves_other_routes(self):
        patch_runtime(self.executable)
        module = self.root / '@deepseek-ai/dsh-compaction-basic/lib/index.js'
        (module.parent.parent / 'package.json').write_text('{"type":"module"}')
        script = '''
import {pathToFileURL} from 'node:url';
const {Engine} = await import(pathToFileURL(process.argv[1]));
const results = [];
for (const flag of ['0', '1', 'true']) {
  process.env.QODE_THREAD_CONTEXT = flag;
  for (const provider of ['qode-local', 'user-added', undefined]) {
    const engine = new Engine(); engine._registerAutomaticCompaction();
    const agent = {session: {requestHeader: () => provider === undefined ? undefined :
      {config: {provider, model: 'test-model'}}}};
    let continuations = 0;
    for (const name of ['agent/pre-step', 'agent/request-error']) {
      const handler = engine.handlers.get(name);
      const value = await handler({agent, signal: new AbortController().signal,
        failure: {code: 'CONTEXT_WINDOW_EXCEEDED'}}, () => {continuations++; return 'next';});
      if (value !== 'next') throw new Error('Native event continuation changed');
    }
    results.push({calls: engine.calls.length, continuations, hooks: engine.handlers.size});
  }
}
console.log(JSON.stringify(results));
'''
        result = subprocess.run(['node', '--input-type=module', '-e', script, str(module)],
                                capture_output=True, text=True, check=True, timeout=10)
        results = json.loads(result.stdout)
        self.assertEqual([value['calls'] for value in results], [2, 2, 2, 0, 2, 2, 2, 2, 2])
        self.assertTrue(all(value['continuations'] == 2 and value['hooks'] == 2 for value in results))

    @unittest.skipUnless(shutil.which('node'), 'Node is unavailable')
    def test_manual_local_compaction_uses_scoped_native_engine_and_fails_closed(self):
        patch_runtime(self.executable)
        module = self.root / '@deepseek-ai/dsh-compaction-basic/lib/index.js'
        (module.parent.parent / 'package.json').write_text('{"type":"module"}')
        script = '''
import assert from 'node:assert/strict';
import {pathToFileURL} from 'node:url';
const {Engine} = await import(pathToFileURL(process.argv[1]));
const signal = new AbortController().signal;
const agent = provider => ({session: {requestHeader: () => ({config: {provider, model: 'fixture'}})},
  options: {provider: 'qode-local', model: 'fallback'}});
process.env.QODE_THREAD_CONTEXT = '1';
const engine = new Engine();
let delegated = 0;
engine.service = {compactNow(owner, current, abort, command) {
  delegated++; assert.equal(owner, engine); assert.equal(command, 'source');
  const scoped = Object.create(owner); scoped.qodeThreadScoped = true;
  return Engine.prototype.compactNow.call(scoped, current, abort, command);
}};
assert.equal(engine.compactNow(agent('qode-local'), signal, 'source'), 'native');
assert.equal(delegated, 1); assert.deepEqual(engine.calls, ['manual']);
assert.equal(engine.compactNow(agent('user-added'), signal, 'source'), 'native');
assert.equal(delegated, 1);
const emptyHeader = agent('qode-local'); emptyHeader.session.requestHeader = () => undefined;
assert.equal(engine.compactNow(emptyHeader, signal, 'source'), 'native');
assert.equal(delegated, 2);
const abort = new AbortController(); abort.abort();
assert.throws(() => engine.compactNow(agent('qode-local'), abort.signal, 'source'), /abort/i);
assert.equal(delegated, 2);
const missing = new Engine();
assert.throws(() => missing.compactNow(agent('qode-local'), signal, 'source'), /settings service is unavailable/);
assert.deepEqual(missing.calls, []);
process.env.QODE_THREAD_CONTEXT = '0';
assert.equal(missing.compactNow(agent('qode-local'), signal, 'source'), 'native');
console.log('manual compaction delegation passed');
'''
        result = subprocess.run(['node', '--input-type=module', '-e', script, str(module)],
                                capture_output=True, text=True, check=True, timeout=10)
        self.assertIn('manual compaction delegation passed', result.stdout)


if __name__ == '__main__':
    unittest.main()
