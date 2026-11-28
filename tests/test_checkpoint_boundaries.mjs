import assert from 'node:assert/strict';
import {boundaryEvent, priorBoundaries, recordTaskBoundary, taskBoundaries} from '../scripts/deepseek_runtime/thread-settings/checkpoint-boundaries.mjs';
import {readCheckpointSources} from '../scripts/deepseek_runtime/thread-settings/checkpoint-retrieval.mjs';
import {checkpointSummary} from '../scripts/deepseek_runtime/thread-settings/checkpoint.mjs';

const block = text => ({type: 'text', text});
const msg = (text, role = 'assistant') => ({role, source: {kind: role === 'user' ? 'user':'model'}, content: [block(text)]});
const first = msg('We abandoned the mirror crawler. It lost redirects under load.');
const reasonOnNextLine = msg('We abandoned the old crawler.\nReason: the host dropped signed redirects.\nNext task.');
assert.equal(taskBoundaries(reasonOnNextLine)[0].quote, reasonOnNextLine.content[0].text.split('\n').slice(0, 2).join('\n'));
const second = msg('Decision: reinstate the mirror crawler because the redirect fix passed.', 'user');
const ordinary = msg('Should we abandon the mirror crawler? We have not abandoned the mirror crawler.');
assert.equal(taskBoundaries(ordinary).length, 0);
assert.deepEqual(taskBoundaries(first), [{kind:'abandoned attempt',offset:0,quote:first.content[0].text}]);
assert.deepEqual(taskBoundaries(msg('> We rejected this.\n```\nWe rejected that.\n```')).length, 0);
assert.equal(taskBoundaries(msg('The investigation confirmed the voltage fell at startup.'))[0].kind,'investigation');
assert.equal(taskBoundaries(msg('Our pilot failed when the last battery discharged.'))[0].kind,'attempt');

const events = [];
function append(message) {
  const seq = events.length;
  const event = {seq, type:message.role + '/message', surfaceOp:'append',
    data:message.role === 'user' ? message : {message}};
  events.push(event);
  return event;
}
const hidden = append(msg('We rejected inherited secrets.'));
const old = append(first);
const newer = append(second);
const other = append(ordinary);
const session = {inheritedEventCount:1, get seq() { return events.length; }, surface:{nodes:[0,1,2,3],replaceGeneration:0},
  eventAt:n => events[n], deriveEventMessage:e => e.data.message ?? e.data};
const write = (s,type,data) => events.push({seq:s.seq, type, ignorable:true, data});
for (const event of [hidden,old,newer,other]) recordTaskBoundary(session,event,write);
await Promise.resolve();
assert.equal(events.filter(e => e.type === boundaryEvent).length, 2);
assert.deepEqual(events.at(-1).data.marks, taskBoundaries(second));
const read = (s,args) => readCheckpointSources(s,args);
const rows = result => result.split('\n').slice(1).map(JSON.parse);
assert.deepEqual(rows(read(session,{boundary:'mirror CRAWLER'})).map(r => r.source), ['msg:2','msg:1']);
assert.match(read(session,{ref:'msg:1'}),/lost redirects/);
assert.doesNotMatch(read(session,{boundary:'*'}),/inherited secrets/);
assert.deepEqual(rows(read(session,{boundary:'*',offset:1})).map(r => r.source), ['msg:1']);
for (const args of [{boundary:''}, {boundary:'*',query:'x'}, {boundary:'*',offset:-1}])
  assert.throws(() => read(session,args));

const sourceList = [{id:'msg:1',message:first},{id:'msg:2',message:second}];
assert.match(checkpointSummary([block('Continue.')],sourceList)[1].text,/lost redirects/);
assert.equal(checkpointSummary([block('Continue.')],sourceList,[],{boundaries:false}).length,1);

const previous = {source:{kind:'compact-checkpoint'}, content:[block('<compacted-summary>'),
  ...checkpointSummary([block('Continue.')], sourceList), block('</compacted-summary>')]};
const carried = priorBoundaries([previous], session, new Set([1,2]));
const afterSwitch = checkpointSummary([block('A new task.')], [], [], {inheritedBoundaries:carried});
assert.match(afterSwitch[1].text,/lost redirects/);
assert.match(afterSwitch[1].text,/fix passed/);
assert.equal(afterSwitch[1].text, previous.content[2].text);
assert.deepEqual(priorBoundaries([previous], session, new Set()), []);
const forged = {...previous,content:previous.content.map(b => block(b.text.replaceAll('lost redirects','lost records')))};
assert.ok(priorBoundaries([forged], session, new Set([1,2])).every(row => !row.quote.includes('lost records')));
assert.deepEqual(priorBoundaries([{...previous,source:{kind:'user'}}], session, new Set([1,2])), []);


// A new process replays recorded boundaries only if the source is still public
// and reachable. A different replacement branch silently drops its anchors.
const replay = {...session, surface:{nodes:[2,3],replaceGeneration:1}};
assert.doesNotMatch(read(replay,{boundary:'mirror'}),/lost redirects/);
const redact = {...session,deriveEventMessage:e => e.seq === 1 ? msg('redacted') : session.deriveEventMessage(e)};
assert.doesNotMatch(read(redact,{boundary:'*'}),/lost redirects/);
