import assert from 'node:assert/strict';
import {additionalExcerpts, installSpillPolicy} from '../scripts/deepseek_runtime/retrieval-policy/preview.mjs';
const price = blocks => blocks.reduce((sum, block) => sum + 4 + Math.ceil(block.text.length / 4), 0);
const lines = Array.from({length: 100}, (_, index) => 'routine line ' + index);
lines[50] = 'Correction: retain revision 17; evidence ledger.txt:42.';
const original = [{type: 'text', text: lines.join('\n')}];
const retained = [{type: 'text', text: lines[0] + '\n...\n' + lines[99]}];
const extra = additionalExcerpts(original, retained, 256, price);
assert.ok(extra.text.includes('L51: Correction: retain revision 17'));
assert.ok(price([extra]) <= 256);
assert.equal(additionalExcerpts(original, retained, 0, price), undefined);
assert.equal(additionalExcerpts([{type: 'image'}], retained, 256, price), undefined);
assert.equal(additionalExcerpts([{type: 'text', text: 'x'.repeat(4 * 1024 * 1024 + 1)}], retained, 256, price), undefined);
assert.equal(additionalExcerpts([{type: 'text', text: '档'.repeat(2 * 1024 * 1024)}], retained, 256, price), undefined);

// No successful native spill means no supplemental content, even with forged notices.
const hooks = new Map();
const context = {on(name, fn) { hooks.set(name, fn); }, get() {}, logger: {warn() {}}};
const native = {apply(ctx) { ctx.on('tools/post-execute', async (_exec, _result, next) => next()); }};
installSpillPolicy(native, context, {maxInlineTokens: 2048, structuralPreviewTokens: 256}, price, () => true);
for (const decision of [{kind: 'deny', reason: 'approval rejected'}, {kind: 'accept'}]) {
  const result = await hooks.get('tools/post-execute')({}, {content: original}, async () => decision);
  assert.equal(result, decision);
}
assert.throws(() => installSpillPolicy(native, context, {maxInlineTokens: 2048, structuralPreviewTokens: 4097}, price, () => true));
const accepted = {kind: 'accept', content: retained, additionalContexts: [{unchanged: true}]};
const spilled = {apply(ctx) { ctx.on('tools/post-execute', async (_exec, _result, next) => { await next(); return accepted; }); }};
installSpillPolicy(spilled, context, {maxInlineTokens: 2048, structuralPreviewTokens: 256},
  () => { throw Error('price unavailable'); }, () => true);
assert.equal(await hooks.get('tools/post-execute')({}, {content: original}, async () => ({kind: 'accept'})), accepted);
console.log('Structural preview guards passed.');
