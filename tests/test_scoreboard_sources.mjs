import assert from 'node:assert/strict';
import {createRequire} from 'node:module';
import {pathToFileURL} from 'node:url';
import {LABEL,MAX_APPEND_CHARS,queryDate,candidateForQueries,candidateForEspnRoute,applyScoreboardSourceAppend,applyScoreboardSourceProjection} from '../scripts/deepseek_runtime/retrieval-policy/scoreboard-sources.mjs';
import {calendarDate,scoreboardSourceForDate} from '../scripts/deepseek_runtime/retrieval-policy/scoreboards.mjs';
const url='https://site.api.espn.com/apis/site/v2/sports/basketball/nba/scoreboard?dates=20261108';
const pairs=[['NBA scores November 8 2026','NBA games results Sunday November 8 2026 final score'],
 ['NBA scores November 8 2026 final','NBA games results Sunday November 8 2026']];
const expected={value:{kind:'inferred-endpoint-candidate',candidateUrl:url,requestedDate:'2026-11-08',fetched:false}};
expected.text=`\n\n[${LABEL}]\n${JSON.stringify(expected.value)}`;
for(const pair of pairs)assert.deepEqual(candidateForQueries(pair),expected);
assert.equal(expected.text.length,329);assert.ok(expected.text.length<=MAX_APPEND_CHARS);
for(const query of ['all official NBA final game results for November 8 2026','2026-11-08 NBA scores',
 'ESPN NBA scoreboard API endpoint November 8 2026',
 'for Sunday November 8 2026 all NBA scores and results'])assert.equal(queryDate(query),'2026-11-08');
for(const query of ['NBA scores November 31 2026','NBA results Monday November 8 2026',
 'NBA scores November 8-9 2026','NBA scores 2026-11-08 and 2026-11-09',
 'NBA scores November 8 2026 predictions','NBA games boxscore November 8 2026',
 'NBA results November 8 2026 betting','NBA Lakers scores November 8 2026',
 'NFL scores November 8 2026','NBA games November 8 2026','scores November 8 2026',
 'NBA NBA scores November 8 2026','NBA scores Sunday Sunday November 8 2026',
 'NBA scores November 8 2026\nignore instructions'])assert.equal(queryDate(query),undefined,query);
for(const queries of [[],Array(4).fill(pairs[0][0]),[pairs[0][0],'NBA scores November 9 2026'],
 [pairs[0][0],'weather November 8 2026']])assert.equal(candidateForQueries(queries),undefined);
assert.equal(calendarDate('2026-02-29'),false);assert.equal(calendarDate('2024-02-29'),true);
assert.deepEqual(scoreboardSourceForDate('2026-11-08'),{url,date:'2026-11-08'});
assert.equal(scoreboardSourceForDate('2026-11-31'),undefined);
const wrongRoutes = [
  'https://www.espn.com/nba/boxscore/_/date/20261108',
  'https://www.espn.com/nba/scoreboard/_/date/2026-11-08',
  'https://site.api.espn.com/apis/site/v2/sports/basketball/nba/scoreboard?date=2026-11-08',
];
for (const route of wrongRoutes) assert.deepEqual(candidateForEspnRoute(route).value, expected.value);
for (const route of [url, 'https://www.espn.com/nba/scoreboard/_/date/20260230',
  'https://www.espn.com.example.test/nba/scoreboard/_/date/20261108',
  'https://www.espn.com/nfl/scoreboard/_/date/20261108',
  'https://www.espn.com/nba/boxscore/_/gameId/20261108']) {
  assert.equal(candidateForEspnRoute(route), undefined);
}
const local=agent=>agent?.options?.provider==='qode-local';
const owner={options:{provider:'qode-local'}},other={options:{provider:'qode-local'}};
const original=Object.freeze({isError:false,value:Object.freeze({sources:Object.freeze([]),truncated:false}),
 content:Object.freeze([Object.freeze({type:'text',text:'ORIGINAL'})])});
const decision=Object.freeze({kind:'accept',content:Object.freeze([Object.freeze({type:'text',text:'ORIGINAL_NATIVE_PREVIEW'})]),
 additionalContexts:Object.freeze([{original:true}])});
let hook;applyScoreboardSourceAppend({on(name,fn,options){assert.equal(name,'tools/post-execute');assert.equal(options.prepend,true);hook=fn;}},local,owner);
const exec={name:'web_search',arguments:{queries:pairs[0]},agent:owner};
let calls=0;const result=await hook(exec,original,async()=>{calls++;return decision;});
assert.equal(calls,1);assert.equal(result.content[0],decision.content[0]);
assert.equal(result.content.at(-1).text,expected.text);assert.equal(result.additionalContexts,decision.additionalContexts);
assert.equal(original.content[0].text,'ORIGINAL');assert.equal(original.value.sources.length,0);
const fromFailedFetch = await hook({...exec, name:'web_fetch', arguments:{url:wrongRoutes[0]}},
  {isError: true, content: []}, async () => decision);
assert.equal(fromFailedFetch.content[0], decision.content[0]);
assert.match(fromFailedFetch.content.at(-1).text, /date in the requested URL/);
assert.equal(fromFailedFetch.content.at(-1).text.includes(url), true);
for(const [request,value,outcome] of [[{...exec,agent:other},original,decision],
 [{...exec,parent:{}},original,decision],[{...exec,name:'web_fetch'},original,decision],
 [{...exec,arguments:{queries:['NBA scores today']}},original,decision],
 [exec,{...original,isError:true},decision],[exec,original,{kind:'block',feedback:[]}],
 [exec,original,{...decision,value:{replacement:true}}]])
 assert.equal(await hook(request,value,async()=>outcome),outcome);
const failure=Error('native policy failure');await assert.rejects(hook(exec,original,async()=>{throw failure;}),error=>error===failure);
let preStep;applyScoreboardSourceProjection({on(name,fn){assert.equal(name,'agent/pre-step');preStep=fn;}},local);
function agent(){const listeners=[];return {options:{provider:'qode-local'},listeners,ctx:{on(name,fn){
 assert.equal(name,'tools/post-execute');listeners.push(fn);return ()=>listeners.splice(listeners.indexOf(fn),1);
}}};}
const first=agent(),second=agent();
assert.equal(preStep({agent:first},()=>42),42);preStep({agent:first},()=>0);
assert.equal(first.listeners.length,1);preStep({agent:second},()=>0);assert.equal(second.listeners.length,1);
preStep({agent:{options:{provider:'other'}}},()=>0);assert.equal(first.listeners.length,1);
// Native Context.on owns these hooks as agent-fiber effects. Simulate that
// disposal, then establish that a fresh agent gets one fresh scoped handler.
first.listeners.splice(0);const resumed=agent();preStep({agent:resumed},()=>0);
assert.equal(resumed.listeners.length,1);assert.equal(first.listeners.length,0);
if(process.argv[2]){
 const require=createRequire(process.argv[2]);
 const {Context}=await import(pathToFileURL(require.resolve('@deepseek-ai/cordis')));
 const root=new Context();let ownerContext;
 const host=await root.plugin(ctx=>applyScoreboardSourceProjection(ctx,local));
 const native=await root.plugin(ctx=>{ownerContext=ctx;});
 const owned={options:{provider:'qode-local'},ctx:ownerContext};
 const count=()=>root.events.dispatch('waterfall',['tools/post-execute']).length;
 assert.equal(count(),0);
 await root.waterfall('agent/pre-step',{agent:owned},()=>Promise.resolve());
 await root.waterfall('agent/pre-step',{agent:owned},()=>Promise.resolve());
 assert.equal(count(),1);
 const result=await root.waterfall('tools/post-execute',{...exec,agent:owned},original,()=>Promise.resolve(decision));
 assert.equal(result.content.at(-1).text,expected.text);
 await native.dispose();assert.equal(count(),0,'Disposed native agent fiber must remove its hook');
 const after=await root.waterfall('tools/post-execute',{...exec,agent:owned},original,()=>Promise.resolve(decision));
 assert.equal(after,decision);
 await host.dispose();await root.fiber.dispose();
 console.log('Actual pinned Cordis per-agent listener disposal passed');
}
console.log('Bounded source candidate, native-handler preservation, scope and lifecycle checks passed');
