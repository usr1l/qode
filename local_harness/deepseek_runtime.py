"""Version-scoped private patches for timing, thread budgets and native chat.

Upstream 0.2.1-rc.5's pi-ai adapter has a mandatory idle watchdog and OpenAI's
SDK interprets timeout=0 as immediate cancellation. These narrow patches make
zero opt out. A trusted launch flag delegates local-model context pressure to
the per-thread guard. Other providers, nonzero timeouts and tools/permissions
stay upstream. The clock adapter preserves native snapshots while providing
fresh local turn readings and deduplicating host/preset clock instances.
Local Chat Completions can add a turn's validated thinking budget through
pi-ai's request payload callback.
"""

import json
import os
from pathlib import Path

from .executables import DEEPSEEK_VERSION, deepseek_install_directory
from .state import atomic_write


def bundled_skill_directory():
    """Use the native host override or Qode's shipped, lowest-priority skill root."""
    return os.environ.get('DSH_BUNDLED_SKILL_DIR',
                          str(Path(__file__).resolve().parents[1] / 'scripts/deepseek_runtime/skills'))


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
    chat = root / "@deepseek-ai/dsh-client-ui-chat"
    metadata = json.loads((chat / "package.json").read_text())
    if (metadata.get("name"), metadata.get("version")) != ("@deepseek-ai/dsh-client-ui-chat", DEEPSEEK_VERSION):
        raise ValueError("DeepSeek chat renderer needs adapter verification")
    replacements = {
        "@deepseek-ai/dsh-client-ui-chat/lib/client.js": [
            # The native live and completed labels share these localized number/unit fragments.
            ('const hours = Math.floor(total / 3600);',
             'const days = Math.floor(total / 86400);\n\t\t\tconst hours = Math.floor(total / 3600) % 24;'),
            ('if (hours > 0) parts.push({',
             'if (days > 0) parts.push({ text: String(days), numeric: true }, '
             '{ text: t("duration.dayUnit"), numeric: false });\n\t\t\tif (total >= 3600) parts.push({'),
            ('"duration.hourUnit": "h ",', '"duration.dayUnit": "d ",\n\t\t\t"duration.hourUnit": "h ",'),
            ('"duration.hourUnit": "小时",', '"duration.dayUnit": "天",\n\t\t\t"duration.hourUnit": "小时",'),
            ('if (s < 60) return t("duration.compactSeconds", { seconds: Math.round(s * 10) / 10 });\n'
             '\t\t\tconst whole = Math.round(s);\n\t\t\treturn t("duration.compactMinutes", {\n'
             '\t\t\t\tminutes: Math.floor(whole / 60),\n\t\t\t\tseconds: whole % 60\n\t\t\t});',
             'if (s < 60) return t("duration.compactSeconds", { seconds: Math.floor(ms / 100) / 10 });\n'
             '\t\t\treturn formatRunDuration(ms, t).map((part) => part.text).join("");'),
            # The native node seat and group seat both decide whether an ended
            # turn may fold. Its answer and terminal error already sit outside
            # the process boundary. Retain the live and interleaved-input guards.
            ('const reason = location.turn.end?.data.reason.kind;\n\t\t\t'
             'return location.turn.status === "open" || reason === "aborted" || reason === "interrupted" || reason === "error";',
             'return location.turn.status === "open";'),
            ('const reason = turnLocation?.end?.data.reason.kind;\n\t\t\t'
             'const alwaysOpen = presentation?.turnClosed === false || presentation?.hasInterleavedInput === true '
             '|| reason === "aborted" || reason === "interrupted" || reason === "error";',
             'const alwaysOpen = presentation?.turnClosed === false || presentation?.hasInterleavedInput === true;'),
            # Flush preceding tool rows before emitting the existing keyed
            # reasoning seat. Both live updates and history use this projector.
            ('if (reasoning(node)) pending.push({\n\t\t\t\t\t\t\tkind: "node",\n'
             '\t\t\t\t\t\t\tkey,\n\t\t\t\t\t\t\tgroupPart: "reasoning"\n\t\t\t\t\t\t});',
             'if (reasoning(node)) {\n\t\t\t\t\t\t\tflush(true);\n'
             '\t\t\t\t\t\t\temit(key, { kind: "node", key, groupPart: "reasoning" });\n\t\t\t\t\t\t}'),
            ('const { expanded, toggle } = useDisclosure();',
             'const { expanded: toggled, toggle } = useDisclosure();\n\t\t\t'
             'const showReasoning = usePresentation((policy) => policy.mode !== "compact");\n\t\t\t'
             'const expanded = showReasoning !== toggled;'),
        ],
        "@deepseek-ai/dsh-time-context/lib/index.js": [
            ('function renderText(now, turn, step, previous, formatter, timeZone, browserContext) {',
             'function renderText(now, turn, step, previous, formatter, timeZone, browserContext, qodeClock = false) {'),
            ('const browserText = renderBrowserTimeZoneContext(browserContext);',
             '''const browserText = qodeClock && browserContext.kind === "missing"
        ? `System time zone for this request: ${timeZone}. Use this clock for the local system date and time unless the user specifies another zone.`
        : renderBrowserTimeZoneContext(browserContext);'''),
            ('${formatTimestamp(now, formatter, timeZone)}',
             "${formatTimestamp(now, formatter, timeZone)}${qodeClock ? ' (' + new Intl.DateTimeFormat('en-US', {weekday: 'long', timeZone}).format(now) + ')' : ''}"),
            ('if (decision.kind === "reject" || signal.aborted) return decision;\n\t\tconst now = Date.now();',
             '''if (decision.kind === "reject" || signal.aborted) return decision;
        const qodeClock = process.env.QODE_TIME_CONTEXT === '1'
            && (agent.session.requestHeader()?.config.provider ?? agent.options.provider) === 'qode-local';
        // The host and a web preset can both mount this native plugin. Keep
        // only the downstream reading; never infer clock identity from text.
        if (qodeClock && decision.messages.some(message => message.source.kind === name)) return decision;
        const now = Date.now();'''),
            ('if (refreshIntervalMs > 0) {',
             'if (refreshIntervalMs > 0 && !(qodeClock && step === 1)) {'),
            ('const text = renderText(now, turn, step, previous, formatterFor(selectedTimeZone), selectedTimeZone, browser);',
             'const text = renderText(now, turn, step, previous, formatterFor(selectedTimeZone), selectedTimeZone, browser, qodeClock);'),
        ],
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
            ('function appendSharedHistory(message, options, messages, toolNames, onReplayDegrade) {',
             '''function appendSharedHistory(message, options, messages, toolNames, onReplayDegrade) {
    // Keep each trusted clock reading visible without making it a new user query.
    if (message.role === "user" && message.source?.kind === "time-context" && message.source.form === "snapshot"
        && options.provider === "qode-local" && process.env.QODE_CLOCK_CONTEXT_MODEL
        && options.model === process.env.QODE_CLOCK_CONTEXT_MODEL
        && message.content.length > 0 && message.content.every(block => block.type === "text")) {
        messages.push({
            role: "user",
            content: "<tool_response>\\nHost clock snapshot:\\n" + flattenText(message) + "\\n</tool_response>",
            timestamp: 0
        });
        return true;
    }'''),
            ('headers: requestHeaders(profile.headers)', '''...options.provider === 'qode-local' && model.api === 'openai-completions'
                        && process.env.QODE_THREAD_CONTEXT === '1'
                        ? {onPayload: (payload, model) => {
                            const budgeted = globalThis[Symbol.for('qode.reasoningPayload')]?.(payload, model) ?? payload;
                            return globalThis[Symbol.for('qode.diagnosticsPayload')]?.(budgeted, model) ?? budgeted;
                        }} : {},
                    headers: requestHeaders(profile.headers)'''),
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
        # Migrate only the exact previous reviewed hook on the pinned adapter.
        # A fresh install starts at the upstream headers expression below.
        if relative == '@deepseek-ai/dsh-llm-pi-ai/lib/index.js':
            previous = """...options.provider === 'qode-local' && model.api === 'openai-completions'
                        && process.env.QODE_THREAD_CONTEXT === '1'
                        ? {onPayload: globalThis[Symbol.for('qode.reasoningPayload')]} : {},
                    headers: requestHeaders(profile.headers)"""
            if text.count(previous) > 1:
                raise ValueError('DeepSeek reasoning hook does not match the reviewed adapter')
            text = text.replace(previous, 'headers: requestHeaders(profile.headers)')
            expected = next(new for old, new in pairs if old == 'headers: requestHeaders(profile.headers)')
            if 'onPayload:' in text and expected not in text:
                raise ValueError('DeepSeek payload hook does not match the reviewed adapter')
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
