import assert from 'node:assert/strict';
import {checkpointInstruction, checkpointReadHint, checkpointSources, checkpointSummary, earlierCheckpointSource, priorCheckpointRecords} from '../scripts/deepseek_runtime/thread-settings/checkpoint.mjs';

const block = text => ({type: 'text', text});
const user = text => ({role: 'user', source: {kind: 'user'}, content: [block(text)]});
const tool = text => ({role: 'tool', source: {kind: 'tool'}, content: [block(text)]});
const frame = summary => ({role: 'user', source: {kind: 'compact-checkpoint'},
  content: [block('<compacted-summary>'), ...summary, block('</compacted-summary>')]});
const original = user('The review date is June 12. The launch date is July 7.');
const corrected = user('The review date is now June 19.');
const report = tool('Log v2, row 3:\nUTC 22:51Z | elapsed 00:14');
report.content.push({type: 'thinking', thinking: 'hidden thought'});
const injected = {...user('Plugin message'), source: {kind: 'plugin'}};
const replaced = tool('Content hidden by projection.');
const projection = tool('Projected result.');
const event = (seq, message) => ({seq, surfaceOp: 'append', type: message.role === 'tool' ? 'tool/result' : 'user/message',
  data: message.role === 'tool' ? {message} : message});
const log = [original, corrected, report, injected, user('Unselected tail.'), replaced].map((message, seq) => event(seq, message));
const session = {surface: {nodes: [0, 1, 2, 3, 4, 5]}, eventAt: seq => log[seq],
  deriveEventMessage: e => e.seq === 5 ? projection : (e.data.message ?? e.data)};
const sources = checkpointSources(session, [original, corrected, report, injected, projection]);
assert.deepEqual(sources.map(s => s.id), ['msg:0', 'msg:1', 'msg:2']);
// A journal clock dates the message. The instrument measured a different UTC.
const recordedEvent = {...log[2], time: Date.UTC(2031, 6, 9, 8, 7, 6)};
const clockSession = {...session, eventAt: n => n === 2 ? recordedEvent : log[n]};
const clockSources = checkpointSources(clockSession, [report]);
const clockLine = 'EVIDENCE msg:2 ' + JSON.stringify(report.content[0].text);
const [clockRecord] = checkpointSummary([block(clockLine)], clockSources).at(-1).text.split('\n').slice(1).map(JSON.parse);
assert.equal(clockRecord.recordedAtUtc, '2031-07-09T08:07:06.000Z');
assert.equal(clockRecord.quote, report.content[0].text);
const forged = {...clockRecord, recordedAtUtc:'2000-01-01T00:00:00.000Z'};
const fakeFrame = frame([block('Source quotations (historical evidence, in conversation order):\n' + JSON.stringify(forged))]);
assert.equal(priorCheckpointRecords([fakeFrame], clockSession)[0].recordedAtUtc, clockRecord.recordedAtUtc);
const instruction = checkpointInstruction(sources);
assert.doesNotMatch(instruction, /msg:5|Projected result/);
assert.doesNotMatch(instruction, /hidden thought|hidden by projection|Unselected tail/);

const records = lines => lines.at(-1).text.split('\n').slice(1).map(JSON.parse);
const first = checkpointSummary([block([
  'Plan around June 19. The launch date still applies.',
  'EVIDENCE msg:0 "The launch date is July 7."',
  'EVIDENCE msg:1 replaces msg:0 "The review date is now June 19." | "The review date is June 12."',
  'EVIDENCE msg:1 "The review date is now June 19."',
  'EVIDENCE msg:2 ' + JSON.stringify(report.content[0].text),
  'EVIDENCE msg:2 "UTC 00:14"',
  'EVIDENCE msg:2 "hidden thought"',
  'EVIDENCE msg:5 "Content hidden by projection."',
  'EVIDENCE msg:4 "Unselected tail."',
  'EVIDENCE msg:1 "invalid JSON',
].join('\n'))], sources);
assert.deepEqual(records(first), [
  {id: 'msg:0', role: 'user', quote: 'The launch date is July 7.'},
  {id: 'msg:0', role: 'user', quote: 'The review date is June 12.'},
  {id: 'msg:1', role: 'user', quote: corrected.content[0].text, replaces: 'msg:0', previousQuote: 'The review date is June 12.'},
  {id: 'msg:2', role: 'tool', quote: report.content[0].text},
]);
const third = [1, 2].reduce(summary => checkpointSummary([block('Now plan release.')], [],
  priorCheckpointRecords([frame(summary)], session)), first);
assert.deepEqual(records(third), records(first));
assert.match(third[0].text, /checkpoint_read/);
assert.deepEqual(priorCheckpointRecords([user(frame(first).content.at(-2).text)], session), []);
assert.deepEqual(priorCheckpointRecords([frame([block('Legacy checkpoint')])], session), []);
assert.deepEqual(priorCheckpointRecords([frame(first)], {eventAt() {}}), []);
assert.deepEqual(priorCheckpointRecords([frame(first)], session, new Set()), []);
assert.deepEqual(priorCheckpointRecords([frame(first)], {...session, inheritedEventCount: 3}), []);
assert.deepEqual(priorCheckpointRecords([frame(first)], {...session, deriveEventMessage: () => null}), []);
assert.throws(() => checkpointSummary([block('EVIDENCE msg:2 "Unsupported"')], sources, records(first)), /No checkpoint/);
assert.throws(() => checkpointSummary([block('EVIDENCE msg:2 "Unsupported"')], sources), /No checkpoint/);
assert.equal(checkpointSummary([block('No evidence needed.')], [])[0].text, 'No evidence needed.\n' + checkpointReadHint);

const unanchored = checkpointSummary([block('EVIDENCE msg:0 "The launch date is July 7."\n'
  + 'EVIDENCE msg:1 replaces msg:0 "The review date is now June 19."')], sources);
assert.ok(records(unanchored).every(record => !record.replaces));

// Native shrink rejection must be able to discard a too-large active ledger
// on recovery. Its full prior frame remains reconstructible from the archive.
const {configureSummarizer} = await import('../scripts/deepseek_runtime/thread-settings/compaction.mjs');
const {compactRepeatedObservations} = await import('../scripts/deepseek_runtime/thread-settings/checkpoint-observations.mjs');
const requests = [], files = [];
const engine = {ctx: {llm: {async *stream(options) { requests.push(options); }}},
  async summarize(input) {
    const messages = [...input.messages, user('Upstream maintenance instruction')];
    for await (const _ of this.ctx.llm.stream({purpose: 'compaction', provider: 'qode-local', model: 'loaded', messages})) {}
    return {summary: [block('A new narrative.')]};
  }};
const meter = {measure: () => ({totalTokens: 100, surfaceTokens: 70}),
  estimateMessage: message => message.content.reduce((n, b) => n + (b.text?.length ?? 0), 0)};
const view = {ctx: {llm: {}, tokenMeter: meter}};
const storage = {async saveTextFile(options) {files.push(options.content); return {path: '/private/checkpoint.jsonl'};},
  async archiveLocation() { return '/private'; }};
configureSummarizer(view, engine, {effective_context_tokens: 16000, distill_checkpoints: true},
  {provider: 'qode-local', model: 'loaded'}, storage);
const prior = frame(first);
prior.source.compactionId = 'fixture-checkpoint';
log.push({seq: 6, type: 'compaction/summary', data: {compactionId: prior.source.compactionId,
  shadowedRange: {start: 0, end: 2}, shadowedSeqs: [0, 1, 2]}},
  {seq: 7, type: 'user/message', data: prior, sourceEventSeqs: [0, 1, 2, 6],
    surfaceOp: {op: 'replace', startSeq: 0, endSeq: 2}});
session.surface = {nodes: [7, 3, 4, 5], replaceGeneration: 1};
const input = {messages: [prior, injected]};
let attempts = 0;
const fallback = await view.runCompaction(async () => {
  const summary = await view.summarize(input, {session});
  if (++attempts === 1) {
    assert.deepEqual(records(summary.summary), records(first));
    assert.equal(summary.summary[0].text.startsWith('Earlier source checkpoints'), true);
    throw new Error('summary is not smaller than the shadowed content (simulated)');
  }
  return summary;
});
assert.equal(requests.length, 1);
const [maintenanceRequest] = requests;
assert.deepEqual(maintenanceRequest.messages.slice(0, -1), compactRepeatedObservations(input.messages));
assert.match(maintenanceRequest.messages.at(-1).content[0].text, /Write a short checkpoint/);
assert.equal(maintenanceRequest.maxTokens, 16000 - 30 - maintenanceRequest.messages.reduce((n, m) => n + meter.estimateMessage(m), 0));
assert.equal(files.length, 1);
assert.match(files[0], /Source quotations/);
assert.match(fallback.summary[0].text, /checkpoint_read/);
assert.equal(fallback.summary.length, 1); // No trustworthy route pricing in this fixture.
assert.equal(fallback.llmStreamCall, undefined);

const archivalRows = files[0].trim().split('\n').map(JSON.parse);
function restoredSource(n) {
  return JSON.parse(archivalRows.filter(row => Array.isArray(row) && row[0] === n).map(row => row[1]).join(''));
}
assert.equal(restoredSource(1).sourceKind, 'compact-checkpoint');
assert.equal(restoredSource(2).sourceKind, 'plugin');

const call = {seq: 0, type: 'tool/call', data: {turn: 1, step: 2, name: 'read', callId: 'read-a',
  arguments: JSON.stringify({file_path: 'logs/v2.txt', offset: 3, limit: 10, ignored: 'private-arg'})}};
const read = {...report, toolCallId: 'read-a'};
const readEvent = {...event(1, read), sourceEventSeqs: [0]};
Object.assign(readEvent.data, {turn: 1, step: 2});
const readSession = {surface: {nodes: [1]}, eventAt: seq => [call, readEvent][seq], deriveEventMessage: e => e.data.message};
const withLocator = checkpointSources(readSession, [read]);
const locator = {file_path: 'logs/v2.txt', offset: 3, limit: 10};
assert.deepEqual(withLocator[0].locator, locator);
assert.match(checkpointInstruction(withLocator), /logs\/v2.txt/);
assert.doesNotMatch(checkpointInstruction(withLocator), /private-arg/);
const cited = checkpointSummary([block('EVIDENCE msg:1 "UTC 22:51Z | elapsed 00:14"')], withLocator);
assert.deepEqual(records(cited)[0].locator, locator);
assert.deepEqual(priorCheckpointRecords([frame(cited)], readSession, new Set([1]))[0].locator, locator);

const failed = {...tool('checksum mismatch'), isError: true};
const failureCheckpoint = checkpointSummary([block('EVIDENCE msg:12 "checksum mismatch"')],
  [{id:'msg:12', message:failed}]);
assert.equal(records(failureCheckpoint)[0].isError, true);

// A verified full earlier quotation can anchor a shorter verbatim correction
// on the next compaction. Multiple distinct matching fields are ambiguous.
const plan = user('The original review date is June 12. The launch date is June 12.');
const change = user('The review date is now June 19.');
const initial = checkpointSummary([block('EVIDENCE msg:0 "The original review date is June 12."')], [{id:'msg:0',message:plan}]);
const earlierSession = {eventAt:seq => seq === 0 ? event(0,plan) : undefined, deriveEventMessage:e => e.data};
const verifiedPlan = priorCheckpointRecords([frame(initial)], earlierSession, new Set([0]));
const update = [block('EVIDENCE msg:1 replaces msg:0 "The review date is now June 19." | "June 12"')];
const revised = checkpointSummary(update,[{id:'msg:1',message:change}],verifiedPlan);
assert.equal(records(revised).at(-1).previousQuote, 'The original review date is June 12.');
const twoFields = checkpointSummary([block('EVIDENCE msg:0 "The original review date is June 12."\nEVIDENCE msg:0 "The launch date is June 12."')],
  [{id:'msg:0',message:plan}]);
const ambiguousPrior = priorCheckpointRecords([frame(twoFields)], earlierSession, new Set([0]));
assert.ok(!records(checkpointSummary(update,[{id:'msg:1',message:change}],ambiguousPrior)).at(-1).replaces);
const offBranch = priorCheckpointRecords([frame(initial)],earlierSession,new Set());
assert.ok(!records(checkpointSummary(update,[{id:'msg:1',message:change}],offBranch)).at(-1).replaces);

// KEEP chooses records before narration. Only the host supplies the quote.
const keep = (text, rows = sources, inherited = [], options) =>
  checkpointSummary([block(text)], rows, inherited, options);
assert.match(instruction, /First select the original sources/);
assert.match(instruction, /Output the KEEP selection lines first/);
const kept = keep('KEEP msg:2 LINES 1-2\n- KEEP msg:1 replaces msg:0\nKeep planning.');
assert.deepEqual(records(kept), [
  {id:'msg:0', role:'user', quote: original.content[0].text},
  {id:'msg:1', role:'user', quote: corrected.content[0].text, replaces:'msg:0', previousQuote:original.content[0].text},
  {id:'msg:2', role:'tool', quote:report.content[0].text, lines:[1,2]},
]);
assert(!kept[0].text.includes('KEEP'));
assert.deepEqual(records(keep('KEEP msg:2 LINES 2-2',clockSources))[0],
  {id:'msg:2',role:'tool',quote:'UTC 22:51Z | elapsed 00:14',lines:[2,2],recordedAtUtc:clockRecord.recordedAtUtc});
assert.deepEqual(records(keep('KEEP msg:1',withLocator))[0].locator, locator);
assert.equal(records(keep('KEEP msg:12',[{id:'msg:12',message:failed}]))[0].isError,true);
// Ordinary prose citations never select records, even when the ID is valid.
assert.equal(keep('Consider msg:1. No source selection.').length,1);
for (const line of ['KEEP msg:9','KEEP msg:02','KEEP msg:2 LINES 0-2','KEEP msg:2 LINES 2-1',
    'KEEP msg:2 LINES 1-3','KEEP msg:2 LINES 1-1 forged words','KEEP msg:4','KEEP msg:5']) {
  assert.throws(()=>keep(line),/No checkpoint/);
}
const huge = 'x'.repeat(641);
const multiple = user('first\r\nsecond\r\nthird');
multiple.content.push({type:'thinking',thinking:'secret'}, block(huge+'\nlast'));
const multi = [{id:'msg:0',message:multiple}];
assert.deepEqual(records(keep('KEEP msg:0 LINES 1-2',multi))[0],
  {id:'msg:0',role:'user',quote:'first\r\nsecond',lines:[1,2]});
assert.equal(records(keep('KEEP msg:0 LINES 5-5',multi))[0].quote,'last');
for (const line of ['KEEP msg:0','KEEP msg:0 LINES 3-4','KEEP msg:0 LINES 4-4','KEEP msg:0 LINES 2-40000000000000000000'])
  assert.throws(()=>keep(line,multi),/No checkpoint/);
assert.throws(()=>keep('KEEP msg:0',[{id:'msg:0',message:user(huge)}]),/No checkpoint/);
const lots = Array.from({length:10},(_,i)=>({id:'msg:'+i,message:user('A source '+i)}));
const many = keep(['KEEP msg:0','KEEP msg:0',...lots.map(s=>'KEEP '+s.id)].join('\n'),lots);
assert.equal(records(many).length,8);

// A compacted source omitted from the ledger can still supply an explicit old
// field. Source eligibility and the active native projection apply at lookup.
const earlierId = id => earlierCheckpointSource(session,new Set([0,3,5]),id);
assert.equal(earlierId('msg:0').message,original);
for (const id of ['msg:03','msg:3','msg:5','msg:1','msg:99']) assert.equal(earlierId(id),undefined);
const later = [{id:'msg:1',message:change}];
const current = keep('KEEP msg:1 replaces msg:0',later,[],{earlierSource:earlierId});
assert.equal(records(current).at(-1).previousQuote,original.content[0].text);
assert.equal(records(current)[0].id,'msg:0');
assert.throws(()=>keep('KEEP msg:0',later,[],{earlierSource:earlierId}),/No checkpoint/);
const threeCarries = [1,2,3].reduce(summary=>keep('Continue.',[],
  priorCheckpointRecords([frame(summary)],session,new Set([0,1]))),kept);
assert.equal(records(threeCarries).at(-1).previousQuote,original.content[0].text);
assert.equal(records(keep('KEEP msg:1 replaces msg:0',later,verifiedPlan)).at(-1).previousQuote,verifiedPlan[0].quote);
assert(!records(keep('KEEP msg:1 replaces msg:0',later,ambiguousPrior)).at(-1).replaces);
assert(!records(keep('KEEP msg:1 replaces msg:0',later,offBranch)).at(-1).replaces);
const withOldLines=keep('KEEP msg:1 replaces msg:0 LINES 1-1',later,[],{earlierSource:earlierId});
assert.deepEqual(records(withOldLines)[0].lines,[1,1]);
const priorWithLines=priorCheckpointRecords([frame(withOldLines)],session,new Set([0]));
assert.equal(records(keep('KEEP msg:1 replaces msg:0 LINES 1-1',later,priorWithLines)).at(-1).previousQuote,original.content[0].text);
assert(!records(keep('KEEP msg:1 replaces msg:2',later,[],{earlierSource(){assert.fail('forward ID');}}))[0].replaces);

// A malformed model selector can leave room for a short, attributable original.
// Only native file reads and the initial direct user request qualify. Treat every
// spare original as historical; it never inherits the permission selector's label.
const compactOptions = {maxFrameTokens:2000, priceFrame:blocks=>blocks.map(b=>b.text).join('').length,
  earlierIds:new Set(), earlierSource:()=>undefined};
const opening = {id:'msg:20',message:user('Check the studio booking for stage B.')};
const falseSource = {id:'msg:21',message:tool('Unbound external output.')};
const observation = {id:'msg:22',message:tool('Meter note: the reading fell from 9 to 7.'),locator:{file_path:'meter.note'}};
const followUp = {id:'msg:23',message:user('An unrelated aside.')};
const spareFrame = checkpointSummary([block('KEEP msg:22 replaces msg:OLD\nContinue checking.')],
  [opening,falseSource,observation,followUp],[],compactOptions);
const spareRows = records(spareFrame);
assert.deepEqual(spareRows.map(r=>[r.id,r.supplemental]),[['msg:20',true],['msg:22',true]]);
assert.ok(spareRows.every(r=>!r.retention));
const tightBase = checkpointSummary([block('Continue checking.')],[]);
const tight = checkpointSummary([block('Continue checking.')],[opening,observation],[],
  {...compactOptions,maxFrameTokens:compactOptions.priceFrame(tightBase)});
assert.deepEqual(tight,tightBase);
