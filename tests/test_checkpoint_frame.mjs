import assert from 'node:assert/strict';
import {completeNativeFrame, shadowedRouteTokens} from '../scripts/deepseek_runtime/thread-settings/checkpoint-frame.mjs';

const message = (role, text) => ({role, content: [{type: 'text', text}]});
const system = message('system','large system envelope');
const first = message('user','reading'), image = message('tool','projected tool result'), tail = message('user','retained tail');
const events = [system,first,null,image,tail].map((data,idx) => ({type:idx===0 ? 'system/message' : 'user/message', data}));
const nodes = [12000,21,0,780,900].map((tokens,seq) => ({seq,tokens,heuristicTokens:5}));
const meter = {measure:() => ({nodes})};
const session = {eventAt:seq => events[seq], deriveEventMessage:e => e.data};
assert.equal(shadowedRouteTokens(meter,session,[system,first,image]),801);
assert.equal(shadowedRouteTokens(meter,session,[system,first]),21);
assert.equal(shadowedRouteTokens(meter,session,[system,image]),undefined);
assert.equal(shadowedRouteTokens(meter,session,[structuredClone(system),first]),undefined);
assert.equal(shadowedRouteTokens({measure:()=>({nodes:nodes.slice(1)})},session,[first,image]),801);

// The controlled native integration supplies an actual rc.5 journal. Comparing blocks also
// covers the exact block boundaries used by DSH's per-block overhead and rounding.
if (process.argv[2]) {
  const {join} = await import('node:path');
  const {pathToFileURL} = await import('node:url');
  const [runtime,root,id] = process.argv.slice(2);
  const load = name => import(pathToFileURL(join(runtime,'@deepseek-ai',name,'lib/index.js')));
  const {Context} = await load('cordis');
  const ctx = new Context();
  const fiber = ctx.plugin(await load('dsh-session-persistence-jsonl'), {root,compression:'zstd'});
  await fiber.await();
  try {
    const handle = await ctx.sessionPersistence.open(id,'read');
    try {
      const {events} = await handle.read(0);
      const summaries = events.filter(e=>e.type==='compaction/summary');
      assert.equal(summaries.length,2);
      assert.equal(summaries[0].data.llmStreamCall,undefined);
      const generated = summaries[1];
      assert.equal(generated.data.llmStreamCall,true);
      const size = blocks => blocks.reduce((n,b)=>n+(b.text?.length ?? 0),0);
      assert.ok(size(generated.data.rawOutput) > size(generated.data.summary) * 2);
      assert.ok(generated.data.maxTokens > 512);
      const replacement = events.find(e=>e.type==='user/message' && e.surfaceOp?.op==='replace'
        && e.sourceEventSeqs.includes(generated.seq));
      assert.deepEqual(replacement.data.content, completeNativeFrame(generated.data.summary));
      assert.ok(generated.data.summary[0].text.includes('checkpoint-sources.jsonl'));
      assert.ok(generated.data.summary.some(b=>b.text.includes('Current depot deadline is July 19.')));
    } finally { await handle.close(); }
  } finally { await fiber.dispose(); }
}
