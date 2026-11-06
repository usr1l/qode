"""Version-scoped private runtime patches for request timing and thread budgets.

Upstream 0.2.1-rc.5's pi-ai adapter has a mandatory idle watchdog and OpenAI's
SDK interprets timeout=0 as immediate cancellation. These narrow patches make
zero opt out. A trusted launch flag delegates local-model context pressure to
the per-thread guard. Other providers, nonzero timeouts and tools/permissions
stay upstream.
"""

import json
from pathlib import Path

from .executables import DEEPSEEK_VERSION, deepseek_install_directory
from .state import atomic_write


def runtime_root(executable):
    entry = Path(executable).resolve(strict=True)
    root = entry.parent.parent
    metadata = json.loads((root / "package.json").read_text())
    if metadata.get("name") != "@deepseek-ai/dsh":
        raise ValueError("Choose the dsh executable from @deepseek-ai/dsh")
    return root.parent.parent


def patch_runtime(executable, *, apply=True):
    root = runtime_root(executable)
    version = json.loads((root / "@deepseek-ai/dsh/package.json").read_text()).get("version")
    if version != DEEPSEEK_VERSION:
        raise ValueError(f"DeepSeek {version} needs adapter verification; tested release is {DEEPSEEK_VERSION}")
    replacements = {
        "@deepseek-ai/dsh-compaction-basic/lib/index.js": [
            ('ctx.on("agent/pre-step", async ({ agent, signal }, next) => {',
             '''ctx.on("agent/pre-step", async ({ agent, signal }, next) => {
            if (process.env.QODE_THREAD_CONTEXT === '1' && routedTarget(agent.session)?.provider === 'qode-local') return next();'''),
            ('ctx.on("agent/request-error", async ({ agent, failure, signal }, next) => {',
             '''ctx.on("agent/request-error", async ({ agent, failure, signal }, next) => {
            if (process.env.QODE_THREAD_CONTEXT === '1' && routedTarget(agent.session)?.provider === 'qode-local') return next();'''),
            ('compactNow(agent, signal, sourceCommandId) {', '''compactNow(agent, signal, sourceCommandId) {
        if (process.env.QODE_THREAD_CONTEXT === '1' && !this.qodeThreadScoped && conversationTarget(agent)?.provider === 'qode-local') {
            signal.throwIfAborted();
            const settings = this.ctx.get('qodeThreadSettings');
            if (!settings) throw new Error('Qode chat settings service is unavailable.');
            return settings.compactNow(this, agent, signal, sourceCommandId);
        }'''),
        ],
        "@deepseek-ai/dsh-llm-pi-ai/lib/index.js": [
            ('streamIdleTimeoutMs: z.number().min(Number.MIN_VALUE)', 'streamIdleTimeoutMs: z.number().min(0)'),
            ('streamIdleTimeoutMs <= 0', 'streamIdleTimeoutMs < 0'),
        ],
        "@deepseek-ai/dsh-timeout/lib/index.js": [
            ('function idleWatchdog(upstream, timeoutMs, code) {', '''function idleWatchdog(upstream, timeoutMs, code) {
    if (timeoutMs === 0) return {
        signal: upstream ?? new AbortController().signal,
        next: (iterator) => iterator.next(),
        pulse() {},
        [Symbol.dispose]() {},
    };'''),
        ],
        "openai/client.mjs": [
            ('const timeout = setTimeout(abort, ms);', 'const timeout = ms === 0 ? undefined : setTimeout(abort, ms);'),
        ],
    }
    changes = []
    for relative, pairs in replacements.items():
        path = root / relative
        original = text = path.read_text()
        for old, new in pairs:
            if new in text:
                continue
            if text.count(old) != 1:
                raise ValueError("DeepSeek runtime patch does not match: " + relative)
            text = text.replace(old, new)
        if text != original:
            changes.append((path, text))
    if changes and not apply:
        raise ValueError("DeepSeek runtime needs Qode integration patches. Run qode harness configure to install the private runtime")
    # Never alter a general-purpose installation.
    if changes and root != (deepseek_install_directory() / "node_modules").resolve():
        raise ValueError("Use qode harness configure to install the private runtime with Qode's timeout patches")
    for path, text in changes:
        atomic_write(path, text)
    return root
