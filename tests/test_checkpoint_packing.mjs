import assert from 'node:assert/strict';
import {checkpointSummary, priorCheckpointRecords} from '../scripts/deepseek_runtime/thread-settings/checkpoint.mjs';

const block = text => ({type:'text', text});
const source = (i, text) => ({id:'msg:' + i, message:{role:'user',source:{kind:'user'},content:[block(text)]}});
const estimate = blocks => 90 + blocks.reduce((sum, b) => sum + b.text.length + 4, 0);
const ask = (text, sources, prior=[], opts={}) => checkpointSummary([block(text)],sources,prior,opts);
const ids = blocks => {
  const ledger = blocks.find(b => b.text.startsWith('Source quotations'));
  return ledger ? ledger.text.split('\n').slice(1).map(JSON.parse) : [];
};
const goal = 'Keep the exhibits protected.';
const old = source(1,'Carry the blue crate upright.');
const revised = source(4,'Carry the blue crate upright and call the supervisor at each transfer.');
const third = source(9,'Carry the blue crate upright with two observers at each transfer.');
const untargeted = source(0,'Store the separate maintenance journal in cabinet B.');
const other = source(5,'Verify the tax receipt at the end of the week.');
const filler = source(8,'The material handling statement applies from the outer gate through the final fork. '.repeat(4));
const line = (directives, text=goal) => directives.join('\n')+'\n'+text;
const prior = ids(ask(line(['KEEP msg:4 replaces msg:1','KEEP msg:0']),[old,revised,untargeted]));
const chosen = line(['KEEP msg:9 replaces msg:4','KEEP msg:5','KEEP msg:8']);
const full = ask(chosen,[third,other,filler],prior);
const chainOnly = ask(line(['KEEP msg:9 replaces msg:4']),[third],prior.filter(r=>r.id!=='msg:0'));
const cap = estimate(chainOnly);
let receipt;
const bounded = (maxFrameTokens, extras={}) => ({maxFrameTokens,priceFrame:estimate,onPacking:r=>{receipt=r;},...extras});
const packed = ask(chosen,[third,other,filler],prior,bounded(cap));
assert.equal(estimate(packed),cap);
assert.deepEqual(ids(packed).map(r=>r.id),['msg:1','msg:4','msg:9']);
assert.equal(ids(packed).at(-1).previousQuote,revised.message.content[0].text);
assert.equal(ids(packed)[1].previousQuote,old.message.content[0].text);
assert.deepEqual(receipt,{tokensBefore:estimate(full),tokensAfter:cap,recordsBefore:6,recordsAfter:3,
  boundariesBefore:0,boundariesAfter:0,narrativeShortened:false});
assert.deepEqual(ask(chosen,[third,other,filler],prior,bounded(estimate(full))),full);

// Ranking follows the current model's selections, independent of chronological output order.
const justOther = ask(line(['KEEP msg:5']),[other]);
const sameLength = source(10,other.message.content[0].text);
for (const [a,b] of [[sameLength,other],[other,sameLength]]) {
  const got=ask(line(['KEEP '+a.id,'KEEP '+b.id]),[other,sameLength],[],bounded(estimate(justOther)+1));
  assert.deepEqual(ids(got).map(r=>r.id),[a.id]);
}
// Oversized connected revisions cannot displace one current fact by splitting a correction.
const small = ask(chosen,[third,other,filler],prior,bounded(estimate(justOther)));
assert.deepEqual(ids(small).map(r=>r.id),['msg:5']);

// The next checkpoint revalidates linked compaction history according to its native lineage.
const sourcesById=new Map([old,revised,third,untargeted,other,filler].map(s=>[Number(s.id.slice(4)),s.message]));
const session={eventAt:seq=>({seq,type:'user/message',surfaceOp:'append',data:sourcesById.get(seq)}),deriveEventMessage:e=>e.data};
const frame={role:'user',source:{kind:'compact-checkpoint'},content:[block('<compacted-summary>'),...packed,block('</compacted-summary>')]};
const inherited=priorCheckpointRecords([frame],session,new Set([1,4,9]));
assert.deepEqual(ids(ask(goal,[],inherited,bounded(cap))),ids(packed));

const reason=source(21,'Decision: delay opening until the lift rail is anchored.');
const factual=[other,reason];
const shortestWithReason=ask(line(['KEEP msg:5']),factual);
const longNarrative=goal+' The coordinator recorded a detailed account of the forklift crew and its movements. '.repeat(50);
const narrativePacked=ask(line(['KEEP msg:5'],longNarrative),factual,[],bounded(estimate(shortestWithReason)+2));
assert(receipt.narrativeShortened);
assert.deepEqual(ids(narrativePacked),ids(shortestWithReason));
assert(narrativePacked.some(b=>b.text.includes('delay opening until')));
assert(narrativePacked[0].text.startsWith(goal+'\n'));
assert.throws(()=>ask(goal,[],[],bounded(80)), /No room for checkpoint framing/);
assert.throws(()=>ask(goal,[],[],{priceFrame:estimate}), /integer budget/);

// Keep the recovery writer's full source locator even when optional records stop fitting.
// Partial model text or selectors cannot contribute anything to an archive-only checkpoint.
const archiveBlock = block('Source-backed checkpoint. Read /private/idx/checkpoint-sources.jsonl. Use checkpoint_read.');
const packArchive = (sources, inherited, budget) => checkpointSummary([block('UNFINISHED proposal.\nKEEP msg:5')], sources,
  inherited, {archiveBlock, ...bounded(budget)});
const baseBudget = estimate([archiveBlock]);
assert.deepEqual(packArchive([other], [], baseBudget),[archiveBlock]);
assert.deepEqual(packArchive([], prior, baseBudget),[archiveBlock]);
assert.throws(() => packArchive([], prior, baseBudget - 1), /No room for checkpoint framing/);
const correction = prior.filter(r => r.id !== 'msg:0');
const roomyArchive = packArchive([other], correction, 4000);
assert.equal(roomyArchive[0],archiveBlock);
assert.deepEqual(ids(roomyArchive),correction);
assert.ok(roomyArchive.every(b => !b.text.includes('UNFINISHED') && !b.text.includes('msg:5')));
assert.deepEqual(packArchive([], correction, estimate(roomyArchive)-1),[archiveBlock]);
const archiveReason = source(18,'We abandoned the route because the bridge closed.');
const markedArchive = packArchive([archiveReason],[],4000);
assert.ok(markedArchive.some(b => b.text.includes('msg:18') && b.text.includes('the bridge closed')));
assert.deepEqual(packArchive([archiveReason],[],baseBudget),[archiveBlock]);
