// Create only private test history through the pinned native persistence API.
import {pathToFileURL} from 'node:url';
import {join} from 'node:path';
import {mkdir, writeFile} from 'node:fs/promises';

const [runtime, home, first, second] = process.argv.slice(2);
const load = name => import(pathToFileURL(join(runtime, '@deepseek-ai', name, 'lib/index.js')));
const {Context} = await load('cordis');
const {SESSION_FORMAT_VERSION} = await load('dsh-session');
const {createUserMessage, createAssistantMessage} = await load('dsh-llm');
const persistence = await load('dsh-session-persistence-jsonl');
const ctx = new Context();
const fiber = ctx.plugin(persistence, {root: join(home, 'sessions'), compression: 'zstd', listConcurrency: 3});
try {
  await fiber.await();
  const cache = join(home, 'storages/session_projcache/sessions');
  await mkdir(cache, {recursive: true});
  for (const [id, cwd, title, preset] of [
    ['session-first', first, 'Fix terminal layout'],
    ['session-second', second, 'Compare local models'],
    ['session-web', first, 'Browser-only chat', 'standard'],
  ]) {
    const header = {version: SESSION_FORMAT_VERSION, id, cwd, createdAt: 1000, delegationDepth: 0, isSeeded: false,
      ...(preset ? {agentPreset: preset} : {})};
    const handle = await ctx.sessionPersistence.create(header);
    try {
      await handle.append([
        {type: 'turn/start', seq: 0, time: 1000, data: {turn: 1}},
        {type: 'user/message', seq: 1, time: 1001, surfaceOp: 'append',
          data: createUserMessage({content: [{type: 'text', text: 'Remember HISTORY_MARKER'}], source: {kind: 'user'}})},
        {type: 'step/start', seq: 2, time: 1001, data: {turn: 1, step: 1}},
        {type: 'assistant/message', seq: 3, time: 1002, surfaceOp: 'append',
          data: {turn: 1, step: 1, stream: [], message: createAssistantMessage({
            content: [{type: 'text', text: 'Saved answer'}], source: {provider: 'qode-local', model: 'fixture'}})}},
        {type: 'step/end', seq: 4, time: 1003, data: {turn: 1, step: 1}},
        {type: 'turn/end', seq: 5, time: 1003, data: {turn: 1, reason: {kind: 'completed'}}},
      ]);
      await handle.flush();
    } finally { await handle.close(); }
    await writeFile(join(cache, id + '.json'), JSON.stringify({version: 7, record: {
      identity: {formatVersion: header.version, createdAt: header.createdAt, cwd, isSeeded: false},
      rows: {title: {ver: 1, seq: 1, val: title}, sessionListMetadata: {ver: 1, seq: 1, val: {lastPromptAt: 1001}}},
    }}));
  }
} finally { await fiber.dispose(); }
