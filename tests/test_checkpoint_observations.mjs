import assert from 'node:assert/strict';
import {activeObservations, compactRepeatedObservations, projectObservationPayload} from '../scripts/deepseek_runtime/thread-settings/checkpoint-observations.mjs';
import {directChat} from '../scripts/deepseek_runtime/thread-settings/lifecycle.mjs';
import {effectiveSettings} from '../scripts/deepseek_runtime/thread-settings/context.mjs';
import {researchFeedback} from '../scripts/deepseek_runtime/retrieval-policy/policy.mjs';

const observation = {type: 'text', text: 'row 1: checksum agreed.\n'.repeat(100)};
const repeated = {type: 'text', text: researchFeedback('This local retrieval returned the same evidence as before.')};
function pair(id, {name = 'read', path = 'record.txt', content = [observation], isError = false} = {}) {
  return [{role: 'assistant', content: [{type: 'tool-call', id, name, arguments: JSON.stringify({file_path: path})}]},
    {role: 'tool', toolCallId: id, isError, content}];
}
const first = pair('first');
const last = pair('last', {content: [observation, repeated]});
const messages = [...first, ...last];
const projected = compactRepeatedObservations(messages);
assert.match(projected[1].content[0].text, /later tool result "last"/);
assert.equal(projected[3], last[1]);
assert.equal(messages[1].content[0], observation);
assert.equal(projected[0], first[0]);

for (const options of [{path: 'different.txt'}, {content: [{type: 'text', text: observation.text + ' changed'}]},
    {isError: true}, {name: 'write'}, {name: 'bash'}, {content: [observation, {type: 'image'}]}]) {
  const different = [...first, ...pair('later', options)];
  assert.equal(compactRepeatedObservations(different), different);
}
const repeatedFailures = [...pair('1', {isError: true}), ...pair('2', {isError: true})];
assert.equal(compactRepeatedObservations(repeatedFailures), repeatedFailures);
const settings = {context_tokens: 8192, max_output_tokens: 512, temperature: .1};
const selected = model => effectiveSettings(settings, {}, {contextWindow: 8192, ...model}).distill_checkpoints;
assert.equal(selected({key: 'qwen3.8-9b-distill', id: 'runtime-123'}), true);
assert.equal(selected({key: 'other', id: 'qwen3.8-9b-distill'}), false);

const supported = (header, preset, tools = []) => directChat(
  {get: () => ({composedPreset: () => preset})}, {session: {header}}, tools);
assert.equal(supported({}, undefined), true);
assert.equal(supported({}, 'standard'), true);
assert.equal(supported({parentSession: 'parent'}, 'standard'), false);
assert.equal(supported({origin: 'subagent'}, undefined), false);
assert.equal(supported({}, 'custom'), false);
assert.equal(supported({}, undefined, [{name: 'run_code'}]), false);

// Real result/call event linkage, including duplicate provider call IDs.
function nativeHistory(specs) {
  const messages = [], events = [];
  for (const spec of specs) {
    if (typeof spec === 'string') {
      const message = {role:'user', source:{kind:'user'}, content:[{type:'text', text:spec}]};
      events.push({seq:events.length, type:'user/message', surfaceOp:'append', data:message});
      messages.push(message);
      continue;
    }
    const args = JSON.stringify(spec.args), id = 'reused-call-id';
    const callBlock = {type:'tool-call', id, name:spec.name, arguments:args};
    const assistant = {role:'assistant',source:{kind:'model'},content:[callBlock]};
    events.push({seq:events.length,type:'assistant/message',surfaceOp:'append',data:{message:assistant}});
    const seq = events.length;
    const data = {turn:1,step:seq,callId:id,name:spec.name,arguments:args};
    events.push({seq,type:'tool/call',data});
    const tool = {role:'tool',source:{kind:'tool',callId:id},toolCallId:id,isError:!!spec.error,content:[{type:'text',text:spec.text}]};
    events.push({seq:seq+1,type:'tool/result',surfaceOp:'append',sourceEventSeqs:[seq],data:{
      turn:1,step:seq,message:tool,meta:spec.meta}});
    messages.push(assistant,tool);
  }
  const session = {surface:{nodes:events.filter(e=>e.surfaceOp).map(e=>e.seq)},inheritedEventCount:0,
    eventAt:i=>events[i],deriveEventMessage:e=>e.type==='user/message'?e.data:e.data.message};
  return {messages,session,events};
}
const path = '/archive/report.txt', lines = Array.from({length:50},(_,i)=>({number:i+1,text:'Verified coordinate '+(i+1)}));
function windowRead(offset, limit, rows = lines) {
  const selected = rows.slice(offset - 1, offset + limit - 1), end = selected.at(-1).number;
  const footer = end === rows.length ? '(End of file - total ' + end + ' lines)' :
    '(Showing lines '+offset+'-'+end+' of '+rows.length+'. Use offset='+(end+1)+' to continue.)';
  const text = '<path>'+path+'</path>\n<type>file</type>\n<content>\n'
    + selected.map(row=>row.number+': '+row.text).join('\n')+'\n\n'+footer+'\n</content>';
  return {name:'read',args:{file_path:path,offset,limit},text,meta:{path,lines:selected,totalLines:rows.length,offset}};
}
const narrow = windowRead(3,24), wide = windowRead(1,35);
const run = (...specs) => {
  const {messages,session} = nativeHistory(specs);
  return compactRepeatedObservations(messages,session);
};
const covered = run(narrow,wide);
assert.match(covered[1].content[0].text,/lines 3-26 of 50.*msg:5.*SHA-256 [a-f0-9]{64}.*msg:2/s);
assert.equal(covered[3].content[0].text,wide.text);
for (const later of [windowRead(4,35),windowRead(1,35,lines.map((row,i)=>i===3?{...row,text:'changed'}:row)),
    {...wide,text:wide.text+'\nWarning: partial reply'}, {...wide,error:true}, {...wide,meta:undefined}]) {
  assert.equal(run(narrow,later)[1].content[0].text,narrow.text);
}
const cycle = run(narrow,{...narrow,text:narrow.text.replace('coordinate 3','coordinate 300')},narrow);
assert.equal(cycle[1].content[0].text,narrow.text);
const object = '0909'.repeat(10);
const command = 'set -o pipefail && git cat-file blob '+object+' | sha256sum --check -';
const check = {name:'bash',args:{command},meta:{cwd:'/checkout'},text:
  Array.from({length:30},(_,i)=>'source/processed-collection-'+i+'.txt: OK\n').join('')};
assert.equal(run(check)[1].content[0].text,check.text);
const stale = run(check,'Continue to the next task.')[1].content[0].text;
assert.match(stale,/reported OK for all 30 entries/);
assert.ok(stale.includes(object) && stale.includes('msg:2'));
for (const dubious of [
  {...check,args:{command:command+' && echo success'}},{...check,args:{command:command.replace(object,'HEAD')}},
  {...check,args:{command:command.replace('set -o pipefail && ','')}},{...check,name:'web_fetch'}, {...check,error:true},
  {...check,text:check.text+'[stderr]\nwarning\n'}, {...check,text:check.text+'[exit code: 1]\n'},
  {...check,text:check.text+'[output truncated; full output: /tmp/F]\n'}, {...check,text:check.text+'last: FAILED\n'},
  {...check,meta:{}},{...check,text:check.text+'[timed out]\n'}
]) assert.equal(run(dubious,'Next')[1].content[0].text,dubious.text);
const broken = nativeHistory([check,'Next']);
broken.events[2].sourceEventSeqs = [0]; // message is not a native call receipt
assert.equal(compactRepeatedObservations(broken.messages,broken.session),broken.messages);


// A genuine completed turn fixes its substitutions. Tool call IDs and the
// exact provider-visible body are checked again before changing the wire.
const activeHistory=nativeHistory(['Inspect the range.',narrow,wide,check,'Continue.',narrow,wide]);
activeHistory.session.deriveMessages=()=>activeHistory.messages;
const changes=activeObservations(activeHistory.session);
assert.equal(changes.size,2);
assert.deepEqual([...changes.keys()].sort((a,b)=>a-b),[3,9]);
const good={model:'dev',messages:[{role:'tool',tool_call_id:'unique',content:narrow.text},{role:'user',content:'Continue.'}]};
const entry=changes.get(3);
const unique=new Map([[3,{...entry,message:{...entry.message,toolCallId:'unique'}}]]);
const projectedWire=projectObservationPayload(good,unique);
assert.notEqual(projectedWire,good);
assert.match(projectedWire.messages[0].content,/rows recur unchanged/i);
assert.equal(projectedWire.messages[1],good.messages[1]);
assert.equal(good.messages[0].content,narrow.text);
for (const body of [[{...good.messages[0],content:'edited on the wire'}],[good.messages[0],good.messages[0]]]) {
  const uncertain={messages:body};assert.equal(projectObservationPayload(uncertain,unique),uncertain);
}
const notARealTurn=nativeHistory([narrow,wide]);
notARealTurn.session.deriveMessages=()=>[...notARealTurn.messages,{role:'user',source:{kind:'user'},content:[]}];
assert.equal(activeObservations(notARealTurn.session).size,0);
const witnesses=nativeHistory(['First.',narrow,'Second.',wide,'Third.']);
witnesses.session.deriveMessages=()=>witnesses.messages;
assert.equal(activeObservations(witnesses.session).size,0);
