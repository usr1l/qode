// Read a controlled test journal through the pinned native storage decoder.
import {join} from 'node:path';
import {pathToFileURL} from 'node:url';
import {boundaryEvent} from '../../scripts/deepseek_runtime/thread-settings/checkpoint-boundaries.mjs';

const [runtime, root, session] = process.argv.slice(2);
const load = name => import(pathToFileURL(join(runtime,'@deepseek-ai',name,'lib/index.js')));
const {Context} = await load('cordis');
const ctx = new Context();
const fiber = ctx.plugin(await load('dsh-session-persistence-jsonl'), {root,compression:'zstd'});
await fiber.await();
try {
  const handle = await ctx.sessionPersistence.open(session,'read');
  try {
    const {events} = await handle.read(0);
    const records = events.filter(event => event.type === boundaryEvent && event.ignorable);
    console.log(JSON.stringify(records.map(e => ({seq:e.seq,...e.data}))));
  } finally { await handle.close(); }
} finally { await fiber.dispose(); }
