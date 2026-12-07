// Read-only native history. No agent, user plugins, provider, or web server mounts.
import {open, realpath} from 'node:fs/promises';
import {constants} from 'node:fs';
import {join, relative, isAbsolute} from 'node:path';
import {pathToFileURL} from 'node:url';

const [runtime, home, action, sessionId] = process.argv.slice(2);
const validId = value => typeof value === 'string' && /^[a-zA-Z0-9_-]{1,256}$/.test(value);
const adoptable = header => validId(header.id) && typeof header.cwd === 'string' && isAbsolute(header.cwd)
  && header.agentPreset === undefined && header.origin !== 'subagent' && header.parentSession === undefined;
const load = name => import(pathToFileURL(join(runtime, '@deepseek-ai', name, 'lib/index.js')));

async function cachedHints(header) {
  let file;
  try {
    const path = await realpath(join(home, 'storages/session_projcache/sessions', header.id + '.json'));
    const within = relative(await realpath(home), path);
    if (within.startsWith('..') || isAbsolute(within)) return {};
    file = await open(path, constants.O_RDONLY | constants.O_NOFOLLOW);
    if (!(await file.stat()).isFile()) return {};
    const bytes = Buffer.alloc(256 * 1024 + 1);
    const {bytesRead} = await file.read(bytes, 0, bytes.length, 0);
    if (bytesRead === bytes.length) return {};
    const document = JSON.parse(bytes.subarray(0, bytesRead).toString('utf8'));
    const {identity, rows} = document.record ?? {};
    if (document.version !== 7 || identity?.formatVersion !== header.version || identity?.cwd !== header.cwd
        || identity?.createdAt !== header.createdAt || (identity?.isSeeded ?? false) !== header.isSeeded) return {};
    return {
      title: rows?.title?.ver === 1 && typeof rows.title.val === 'string' ? rows.title.val.slice(0, 240) : undefined,
      updatedAt: rows?.sessionListMetadata?.ver === 1 ? rows.sessionListMetadata.val?.lastPromptAt : undefined,
    };
  } catch { return {}; }
  finally { await file?.close(); }
}

let fiber;
try {
  if (!['list', 'read'].includes(action) || (action === 'read' && !validId(sessionId))) throw Error('Invalid history request');
  const {Context} = await load('cordis');
  const persistence = await load('dsh-session-persistence-jsonl');
  const ctx = new Context();
  fiber = ctx.plugin(persistence, {root: join(home, 'sessions'), compression: 'zstd', listConcurrency: 3});
  await fiber.await();
  const signal = AbortSignal.timeout(6000);
  if (action === 'list') {
    const stored = (await ctx.sessionPersistence.list({signal})).filter(row => adoptable(row.header));
    stored.sort((a, b) => b.header.createdAt - a.header.createdAt);
    const rows = [];
    for (const {header} of stored.slice(0, 200)) {
      const hints = await cachedHints(header);
      rows.push({id: header.id, cwd: header.cwd, title: hints.title || 'Untitled chat',
        updatedAt: Number.isSafeInteger(hints.updatedAt) ? hints.updatedAt : header.createdAt});
    }
    rows.sort((a, b) => b.updatedAt - a.updatedAt);
    process.stdout.write(JSON.stringify({chats: rows, hasMore: stored.length > rows.length}) + '\n');
  } else {
    const stored = await ctx.sessionPersistence.stat(sessionId, {signal});
    if (!stored || !adoptable(stored.header)) throw Error('This chat cannot be resumed by the terminal');
    if (stored.sizeBytes > 8 * 1024 * 1024) throw Error('Chat preview exceeds the 8 MiB read limit; use /resume ID to continue it');
    const handle = await ctx.sessionPersistence.open(sessionId, 'read', {signal});
    try {
      const {events} = await handle.read(0, undefined, {signal});
      if (events.some(event => event.type === 'agent-preset/selected')) throw Error('This chat uses a web preset; open it with qode web');
      const messages = [];
      let chars = 0, truncated = false;
      for (let i = events.length - 1; i >= 0; i--) {
        const event = events[i];
        if (!['user/message', 'assistant/message'].includes(event.type)) continue;
        const message = event.type === 'user/message' ? event.data : event.data?.message;
        if (event.type === 'user/message' && message?.source?.kind !== 'user') continue;
        const content = message?.content;
        if (!Array.isArray(content)) continue;
        let text = content.filter(block => block.type === 'text' && typeof block.text === 'string')
          .map(block => block.text).join('\n');
        if (!text) continue;
        if (messages.length >= 60 || chars >= 100000) { truncated = true; break; }
        if (text.length > 100000 - chars) { text = text.slice(0, 100000 - chars); truncated = true; }
        messages.push({role: event.type === 'user/message' ? 'user' : 'assistant', text});
        chars += text.length;
      }
      process.stdout.write(JSON.stringify({id: handle.header.id, cwd: handle.header.cwd,
        messages: messages.reverse(), truncated}) + '\n');
    } finally { await handle.close(); }
  }
} catch (error) {
  process.stderr.write(String(error?.message || error).slice(0, 1200) + '\n');
  process.exitCode = 1;
} finally {
  await fiber?.dispose();
}
