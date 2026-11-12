import assert from 'node:assert/strict';
import {createRequire} from 'node:module';
import {pathToFileURL} from 'node:url';
import {applyWebImageProjection, omitInlineImageData} from '../scripts/deepseek_runtime/retrieval-policy/web-images.mjs';
const payload='A'.repeat(160), image=`![Warriors logo](data:image/svg+xml;base64,${payload})`;
assert.equal(omitInlineImageData(image),'[Image: Warriors logo; inline data omitted]');
assert.equal(omitInlineImageData(`before ${image} after`),'before [Image: Warriors logo; inline data omitted] after');
assert.equal(omitInlineImageData(`![logo](<data:image/png;base64,${payload}> "caption")`),
  '[Image: logo; title "caption"; inline data omitted]');
assert.equal(omitInlineImageData(`![logo \\[draft\\]](data:image/png;base64,${payload})`),
  '[Image: logo \\[draft\\]; inline data omitted]');
for (const text of [`\`${image}\``, `\`\`example \`${image}\`\`\``, `\`\`\`markdown\n${image}\n\`\`\`\n`,
  `~~~\n${image}\n~~~\n`, '    '+image, '\t'+image, '\\'+image,
  `> \`\`\`\n> ${image}\n> \`\`\``, `> > \`\`\`\n> > ${image}\n> > \`\`\``,
  `Fetched https://example.test/?example=${image} (HTTP 200)`,
  `![remote](https://example.com/image.png)`, `![short](data:image/png;base64,AAAA)`,
  `data:image/png;base64,${payload}`, `![unclosed](data:image/png;base64,${payload}`,
  `![unclosed](<data:image/png;base64,${payload})`, `![unopened](data:image/png;base64,${payload}>)`,
  `![unclosed [label](data:image/png;base64,${payload})`,
  '!['.repeat(100000) + ' data:image/png'])
  assert.equal(omitInlineImageData(text),text);
const table='Date: 2026-11-07\n| Player | Points | Rebounds |\n| A | 21 | 9 |\n| B | 17 | 3 |\n[Source](https://example.com/boxscore)';
assert.equal(omitInlineImageData(table),table);
assert.equal(omitInlineImageData(`\`literal\` ${image}`),`\`literal\` [Image: Warriors logo; inline data omitted]`);
let handler;
applyWebImageProjection({on(name, fn, options){assert.equal(name,'tools/post-execute');assert.equal(options.prepend,true);handler=fn;}},()=>true);
const original=Object.freeze({isError:false,value:Object.freeze({statusCode:200,body:Object.freeze({kind:'html',content:'RAW_HTML'})}),
  content:Object.freeze([Object.freeze({type:'text',text:image})])});
const retained=Object.freeze({kind:'accept',content:Object.freeze([Object.freeze({type:'text',text:image+'\nFULL_SPILL_LOCATOR'})]),
  additionalContexts:Object.freeze([{example:true}])});
const projected=await handler({name:'web_fetch'},original,async()=>retained);
assert.equal(original.value.body.content,'RAW_HTML');
assert.equal(original.content[0].text,image);
assert.equal(projected.content[0].text,'[Image: Warriors logo; inline data omitted]\nFULL_SPILL_LOCATOR');
assert.equal(projected.additionalContexts,retained.additionalContexts);
for(const [exec,result,decision] of [
  [{name:'read'},original,retained], [{name:'web_fetch',parent:{}},original,retained],
  [{name:'web_fetch'},{...original,isError:true},retained],
  [{name:'web_fetch'},{...original,value:{...original.value,statusCode:404}},retained],
  [{name:'web_fetch'},{...original,value:{body:{kind:'text',content:image}}},retained],
  [{name:'web_fetch'},{...original,value:{...original.value,body:{kind:'html',content:'<PRE>example</PRE>'}}},retained],
  [{name:'web_fetch'},original,{kind:'block',feedback:[]}],
  [{name:'web_fetch'},original,{kind:'accept',value:{replacement:true}}]])
  assert.equal(await handler(exec,result,async()=>decision),decision);

if (process.argv[2]) {
  const require = createRequire(process.argv[2]);
  const {formatFetchOutput} = await import(pathToFileURL(require.resolve('@deepseek-ai/dsh-tool-web')));
  const spill = await import(pathToFileURL(require.resolve('@deepseek-ai/dsh-spill-policy')));
  async function nativeProjection(html, url = 'https://example.test/source') {
    const hooks = [], saved = [];
    const ctx = {on(name, fn, options) {if (name === 'tools/post-execute') options?.prepend ? hooks.unshift(fn) : hooks.push(fn);},
      get(name) {if(name === 'spillStore') return {async saveText(record) {
        saved.push(record); return {locator:'spill://fixture/full',retrievalHint:'Use read.'};
      }};}, logger:{warn(message){throw Error(message);}}};
    spill.apply(ctx, {maxInlineTokens:2048});
    applyWebImageProjection(ctx,()=>true);
    const value = {url,statusCode:200,body:{kind:'html',content:html},truncated:false};
    const full = formatFetchOutput(value,200000);
    const result = {value,content:[{type:'text',text:full}],isError:false};
    const exec = {name:'web_fetch',callId:'fixture',agent:{session:{header:{id:'fixture'}}}};
    const step = i => i === hooks.length ? Promise.resolve({kind:'accept'}) : hooks[i](exec,result,()=>step(i+1));
    const decision = await step(0);
    assert.equal(result.value,value);
    assert.equal(result.content[0].text,full);
    assert.ok(saved.length === 0 || saved[0].content === full);
    return {full,preview:(decision.content??result.content).map(block=>block.text).join(''),saved};
  }
  for (const html of [`<blockquote><pre><code>${image}</code></pre></blockquote>`,
    `<p><code>${image}</code></p>`]) {
    const result = await nativeProjection(html);
    assert.equal(result.preview,result.full);
  }
  const lostFence = await nativeProjection('<p>'+'Ordinary page introduction. '.repeat(1000)+'</p><pre><code>'
    +'technical sample line\n'.repeat(1000)+image+'</code></pre>');
  assert.equal(lostFence.saved.length,1);
  assert.ok(lostFence.preview.includes(image));
  assert.ok(!lostFence.preview.includes('inline data omitted'));
  const url = new URL('https://example.test/?example='+image.replace('Warriors logo','literal')).href;
  const source = await nativeProjection('<p>Factual total: 21.</p>',url);
  assert.equal(source.preview,source.full);
  console.log('Native formatter, source URL, and lost spill fence regressions passed');
}
console.log('Web image projection preservation and exclusion checks passed');
