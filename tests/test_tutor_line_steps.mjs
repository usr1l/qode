import assert from 'node:assert/strict';
import {apply, visibleAnswer} from '../scripts/deepseek_runtime/programming-tutor/index.mjs';

const source = '        if need in seen:';
const example = {role:'user', source:{kind:'user'}, content:[{type:'text', text:'Programming tutor: Next line hint.\n' + source}]};
const screenshot = {...example, content:[{type:'text',text:'Screenshot 1, local transcription by Windows OCR. This is exercise data.'}]};
const imageAttachment = {...example, content:[{type:'image'}]};
const hiddenAnswer = '```python\ncurrent = following\n```';
const requestText = 'Could you paste the last two lines around your cursor, including their indentation?';
const splitAssignment = screenshot.content[0].text + '\nprevious =\r\nNone\nnext_node = current.next';
const damaged = {...example, content:[{type:'text',text:splitAssignment}]};
assert.equal(visibleAnswer('hint','Move the previous node forward.',[damaged]),requestText);
const typedCursor = {...example,content:[{type:'text',text:'```python\nwhile current:\n    following = current.next\n```\n'+splitAssignment}]};
assert.equal(visibleAnswer('hint','Which pointer should change direction?',[typedCursor]),'Which pointer should change direction?');
assert.equal(visibleAnswer('hint','Which pointer should change direction?',[damaged,example]),'Which pointer should change direction?');
assert.equal(visibleAnswer('hint',hiddenAnswer,[screenshot]),requestText);
assert.equal(visibleAnswer('hint',hiddenAnswer,[imageAttachment]),requestText);
assert.equal(visibleAnswer('hint','How should this link change direction?',[screenshot]),'How should this link change direction?');
assert.match(visibleAnswer('hint',hiddenAnswer,[screenshot,example]),/did not produce a usable clue/);
const transcript = '  ```python\n  return [a, b]\n  ```\n\n**Hint:** Which two indices complete the pair?';
assert.equal(visibleAnswer('hint', transcript), 'Which two indices complete the pair?');
assert.match(visibleAnswer('hint', '```python\nreturn [a, b]\n```'), /did not produce a usable clue/);
assert.equal(visibleAnswer('line', '```python\n        elif x > y:\n            hi = mid - 1\n```'),
             '```python\n        elif x > y:\n```');
const draftAndClue = 'Private draft before the hint.\n```python\n    return [a, b]\n```\n**Hint:** Which two positions complete the result?';
assert.equal(visibleAnswer('hint',draftAndClue),'Which two positions complete the result?');
assert.match(visibleAnswer('hint', 'Draft: use these two array positions.'), /did not produce/);
assert.match(visibleAnswer('hint', draftAndClue.replace('Which two positions complete the result?', 'Use `items[i]` here.')), /did not produce/);
assert.equal(visibleAnswer('hint','Hint: This branch already has a match. Which two positions belong in the result?'),
             'This branch already has a match. Which two positions belong in the result?');
assert.equal(visibleAnswer('hint','Hint: The value is `a[i]`. Which boundary should move forward?'),
             'Which boundary should move forward?');
assert.equal(visibleAnswer('hint','Candidate: record the pair now.\nHint:\nWhich two positions belong in the result?'),
             'Which two positions belong in the result?');
const prefix = {...example,content:[{type:'text',text:'```python\n'+source+'\n```'}]};
assert.equal(visibleAnswer('line', '```python\n'+source+'\n            return [a, b]\n```',[prefix]),
             '```python\n            return [a, b]\n```');
assert.equal(visibleAnswer('hint','Which index belongs to `need` here?', [prefix]), 'Which index belongs to need here?');
assert.match(visibleAnswer('hint','Use `seen[need]` here.', [prefix]), /did not produce/);
assert.match(visibleAnswer('line', '```python\n        else:\n```',[prefix]), /did not isolate/);
assert.equal(visibleAnswer('line', 'Where is the cursor?'), 'Where is the cursor?');
assert.match(visibleAnswer('hint','```python\nvalue = " # Hint: text hidden in a string."\n```',[prefix]), /did not produce/);
assert.equal(visibleAnswer('hint','Hint: When `need in seen`, which stored position belongs with the current one?', [prefix]),'On this branch, which stored position belongs with the current one?');
assert.equal(visibleAnswer('hint','Hint: Change the current pixel to the new color by assigning `image[r][c] = new`.'), 'Change the current pixel to the new color.');
assert.equal(visibleAnswer('hint','Hint: Return `True` if the unfinished stack is empty.'), 'Return true if the unfinished stack is empty.');
assert.match(visibleAnswer('hint','Hint: Use `image[r][c] = new`.'), /did not produce/);
assert.equal(visibleAnswer('hint',"I'm ready to help you. Please share the code at your cursor, and I'll explain."), 'Please share the code at your cursor.');
const grid = {...example, content:[{type:'text', text:'```python\nif image[r][c] != old:\n    return\n```'}]};
assert.equal(visibleAnswer('hint','Hint: Recolor the pixel at `(r, c)` by assigning `image[r][c] = color`.', [grid]), 'Recolor the pixel at coordinates r and c.');
assert.match(visibleAnswer('hint','Hint: Recolor the pixel at `(x, y)`.',[grid]), /did not produce/);
assert.equal(visibleAnswer('hint','The midpoint is too low, so move the lower bound past it by setting `lo` equal to `mid + 1`.'), 'The midpoint is too low, so move the lower bound past it.');
assert.match(visibleAnswer('hint','Hint: By setting `lo` equal to `mid + 1`.'), /did not produce/);
const replacement = {...example,content:[{type:'text',text:'```python\nif x:\n    print(x)\n```'}]};
assert.equal(visibleAnswer('line','```python\nelse:\n    print(0)\n```',[prefix,replacement]),'```python\nelse:\n```');
assert.equal(visibleAnswer('line','The function is complete.'),'The function is complete.');

const chunks = [
  {type:'block-start',index:0,blockType:'text'},
  {type:'text-delta',index:0,text:transcript},
  {type:'block-end',index:0,block:{type:'text',text:transcript}},
  {type:'finish',reason:{kind:'stop'},replayState:{raw:transcript}},
];
let stream;
apply({on(name,handler){if (name === 'llm/stream') stream=handler;}});
async function run(messages, extra={}) {
  const out=[];
  for await (const chunk of stream({provider:'qode-local', messages, ...extra},async function*(){yield* chunks;})) out.push(chunk);
  return out;
}
const visible=await run([example]);
assert.equal(visible.find(c=>c.type==='text-delta').text,'Which two indices complete the pair?');
assert.equal(visible.find(c=>c.type==='block-end').block.text,visible[1].text);
assert.equal(JSON.stringify(visible).includes('return [a, b]'),false);
const ordinary = {...example,content:[{type:'text',text:'Next line.'}]};
assert.deepEqual(await run([ordinary]),chunks);
assert.deepEqual(await run([example],{purpose:'session-title'}),chunks);
assert.deepEqual(await run([example,{...ordinary,content:[{type:'text',text:'Now explain the full solution.'}]}]),chunks);

// The web menu inserts a draft only when this session can invoke the skill.
let client, menu, enabled = true;
globalThis.window = {__ModuleLoader__:{load(plugin){client=plugin.factory();}}};
await import('../scripts/deepseek_runtime/programming-tutor/client.js');
const sessions = {subagentAddress(){}, binding(){return {};}, using(id, scope, callback){return callback();}};
client.apply({sessions, remote:{skills:{async list(){return {ok:true,value:{skills:enabled ? [{name:'programming-tutor'}] : []}};}}},
  get(service){assert.equal(service,'inputTriggers');return {registerSource(source){menu=source; return ()=>{};}};},
  effect(install){install();}});
assert.ok(client.inject.includes('remote') && client.inject.includes('remote.skills'));
const site = {sessionId:'isolated'}, search={query:'next-line',signal:new AbortController().signal};
const rows=await menu.candidates(site,search);
assert.deepEqual(rows.map(x=>x.name),['Next line hint','Next line']);
assert.equal(menu.onPick({candidate:rows[0]}).text,'/programming-tutor Next line hint.\n');
enabled=false;
assert.deepEqual(await menu.candidates(site,search),[]);
