// Local socket and deterministic embeddings only. No generation or model installation.
import assert from 'node:assert/strict';
import {createServer} from 'node:http';
import {mkdtemp, chmod, rm, symlink} from 'node:fs/promises';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {addCheckpointRecall} from '../scripts/deepseek_runtime/thread-settings/checkpoint-retrieval.mjs';
import {checkpointSemanticClient, semanticCheckpointPassages} from '../scripts/deepseek_runtime/thread-settings/checkpoint-semantic.mjs';
import {passageWindows} from '../scripts/deepseek_runtime/thread-settings/checkpoint-passages.mjs';

const question = 'Where can the visitor recover the photographic materials?';
const positive = 'Retrieval marker. Cabinet holds negatives.';
const vector = value => [value, Math.sqrt(1 - value * value), ...Array(766).fill(0)];
const predict = text => vector(text.startsWith('search_query:') ? 1 : text.includes('Retrieval marker') ? .9 : .2);
const embed = async inputs => inputs.map(predict);
const source = (seq, text, role='tool') => ({seq, text, role});
const long = 'f'.repeat(679) + '🪄 ' + positive + 'f'.repeat(530);
const unrelated = source(2, 'unrelated material '.repeat(85));
const lookup = (sources, query=question, client=embed) => semanticCheckpointPassages(sources, query, client);
const [winner] = await lookup([source(1,long), unrelated]);
assert.equal(winner.start, 480);
assert(long.slice(winner.start, winner.start + winner.text.length) === winner.text);
assert.deepEqual(await lookup([source(1,long+'x'.repeat(500)+positive),unrelated]), []);
assert.deepEqual(await lookup([source(1,long), source(2,positive)]), []);
assert.deepEqual(await lookup([source(1,'a'.repeat(480*96)),source(2,positive)]), []);
for (const query of ['Read msg:57.', 'Search notes-v2.tsv', 'msg:garbled']) {
  assert.deepEqual(await lookup([source(1,positive),unrelated], query, () => assert.fail('explicit source lookup')), []);
}
const unicode = 'a'.repeat(479)+'😀'+'b'.repeat(158)+'😀'+'c'.repeat(800);
for (const {text,start} of passageWindows(unicode)) {
  assert.equal(unicode.slice(start,start+text.length),text);
  assert(text.isWellFormed());
}
const checkSources=[source(1,positive),source(2,'separate topic')];
assert.deepEqual(await lookup(checkSources,question,async()=>[[],[],[]]),[]);
assert.deepEqual(await lookup(checkSources,question,async()=>[vector(1),vector(1).fill(NaN),vector(.2)]),[]);
assert.deepEqual(await lookup(checkSources,question,async()=>[vector(1),vector(.71),vector(.68)]),[]);
assert.deepEqual(await lookup(checkSources,question,async()=>[vector(1),vector(.69),vector(.20)]),[]);

const content=text=>[{type:'text',text}];
function fixture(active=[]) {
  const msg=(role,text)=>({role,source:{kind:role==='user'?'user':'model'},content:content(text)});
  const event=(seq,role,text)=>({seq,type:role+'/message',surfaceOp:'append',
    data:role==='user'?msg(role,text):{message:msg(role,text)}});
  const frame={role:'user',source:{kind:'compact-checkpoint', compactionId:'test'},content:content('checkpoint')};
  const events=[event(0,'user','unreachable private'),event(1,'assistant',long),event(2,'user','other public words'),
    event(3,'user','hidden private'),{seq:4,type:'compaction/summary',data:{compactionId:'test',shadowedSeqs:[1,2,3],
      shadowedRange:{start:1,end:3}}},{seq:5,type:'user/message',surfaceOp:{op:'replace',startSeq:1,endSeq:3},
      data:frame,sourceEventSeqs:[4,1,2,3]},...active.map(([role,text],i)=>event(i+6,role,text))];
  const session={seq:events.length,inheritedEventCount:0,surface:{nodes:events.slice(5).map(e=>e.seq),replaceGeneration:1},
    eventAt:seq=>events[seq],deriveEventMessage:e=>e.seq===3?msg('user','hidden by projection'):e.type==='user/message'?e.data:e.data.message};
  session.deriveMessages=()=>session.surface.nodes.map(seq=>session.deriveEventMessage(events[seq]));
  return {session,frame};
}
const meter={estimateMessage:m=>m.content[0].text.length,measure:()=>({totalTokens:100})};
const settings={distill_checkpoints:true,effective_context_tokens:32768,max_output_tokens:1024};
const user=x=>({role:'user',...x});
const turning=q=>[user({source:{kind:'user'},content:content(q)})];
const inject=(session,messages,client)=>addCheckpointRecall(session,messages,meter,settings,user,client);
const messages=turning(question), observed=[];
const audited=async inputs=>{ observed.push(...inputs); return embed(inputs); };
let fx=fixture();
const result=await inject(fx.session,messages,audited);
assert.equal(result.length,2);
assert.deepEqual(result[0].source.passages,[[1,480]]);
assert(!observed.some(x=>x.includes('private')));
for (const active of [[['user','New schedule']], [['assistant','Correction: cabinet emptied.']], [['assistant',positive]]]) {
  assert.equal(await inject(fixture(active).session,messages,embed),messages);
}
fx=fixture();
fx.frame.content=content('Source quotations (historical evidence, in conversation order):\n'+
  JSON.stringify({id:'msg:2',quote:'other public words',replaces:'msg:1',previousQuote:'Cabinet holds negatives.'}));
fx.frame.content.push(...content('</context_checkpoint>'));
assert.equal(await inject(fx.session,messages,embed),messages);
fx=fixture();
assert.equal(await inject(fx.session,messages,async inputs=>{ fx.session.seq++; return embed(inputs); }),messages);
const expected=turning('Read msg:1');
assert.equal((await inject(fixture().session,expected,()=>assert.fail('explicit ref read'))).length,2);

const directory=await mkdtemp(join(tmpdir(),'qode-emb-test-'));
const socket=join(directory,'embed.sock');
const props={model_alias:'qode-checkpoint-nomic-v1.5',model_path:'/models/nomic-embed-text-v1.5.Q4_K_M.gguf',is_sleeping:false};
let properties=props, mode='reply', posts=[];
const server=createServer(async (req,res)=>{
  const json=data=>{res.writeHead(200,{'Content-Type':'application/json'});res.end(JSON.stringify(data));};
  if (req.url==='/props') return json(properties);
  assert.equal(req.url,'/v1/embeddings');
  let body='';
  for await (const chunk of req) body+=chunk;
  const {input,model}=JSON.parse(body);
  assert.equal(model,props.model_alias);
  posts.push(input);
  if(mode==='stall') return;
  if(mode==='redirect') {res.writeHead(302,{location:'https://invalid.invalid'});return res.end();}
  json({data:input.map((t,index)=>({index:mode==='invalid'?0:index,embedding:predict(t)})).reverse()});
});
try {
  await new Promise((resolve,reject)=>server.once('error',reject).listen(socket,resolve));
  const client=checkpointSemanticClient(socket), owner={};
  assert.equal(checkpointSemanticClient('http://127.0.0.1'),undefined);
  assert.equal(checkpointSemanticClient('relative.sock'),undefined);
  const trials=async (clientOwner=owner,signal)=>semanticCheckpointPassages(checkSources,question,client,signal,clientOwner);
  assert.deepEqual((await trials()).map(x=>x.seq),[1]);
  assert.deepEqual((await trials()).map(x=>x.seq),[1]);
  assert.deepEqual(posts.map(x=>x.length),[3,1]);
  assert.equal((await trials({})).length,1);
  assert.deepEqual(posts.map(x=>x.length),[3,1,3]);
  properties={...props,model_alias:'unknown model'};
  assert.deepEqual(await trials(),[]);
  assert.equal(posts.length,3);
  properties=props;
  await chmod(directory,0o755);
  assert.deepEqual(await trials(),[]);
  assert.equal(posts.length,3);
  await chmod(directory,0o700);
  await symlink(socket,join(directory,'alias.sock'));
  const alias=checkpointSemanticClient(join(directory,'alias.sock'));
  assert.deepEqual(await lookup(checkSources,question,alias),[]);
  for(mode of ['invalid','redirect','stall']) assert.deepEqual(await trials({},AbortSignal.timeout(100)),[]);
} finally {
  server.closeAllConnections();
  await new Promise(resolve=>server.close(resolve));
  await rm(directory,{recursive:true,force:true});
}
