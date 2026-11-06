// Offline current-policy experiment. No server, model, browser, or history access.
import assert from 'node:assert/strict';
import fs from 'node:fs';
import {createRequire} from 'node:module';
import {pathToFileURL} from 'node:url';
import {spillCases} from './fixtures/spill_cases.mjs';
import {installSpillPolicy} from '../scripts/deepseek_runtime/retrieval-policy/preview.mjs';

export async function measureSpill(runtimePackage, budgets = [1024, 2048, 4096], structuralPreviewTokens = 0) {
  const require = createRequire(runtimePackage);
  const spill = await import(pathToFileURL(require.resolve('@deepseek-ai/dsh-spill-policy')));
  const {estimateContent} = await import(pathToFileURL(require.resolve('@deepseek-ai/dsh-token-meter/estimate')));
  const rows = [];
  for (const budget of budgets) {
    const hooks = new Map();
    const saved = new Map();
    const warnings = [];
    let count = 0;
    const ctx = {
      on(name, fn) { hooks.set(name, fn); },
      get(name) {
        if (name !== 'spillStore') return undefined;
        return {async saveText(record) {
          const locator = 'spill://synthetic/' + (++count);
          saved.set(locator, record);
          return {locator, retrievalHint: 'Use read to retrieve the complete result.'};
        }};
      },
      logger: {warn(message) { warnings.push(message); }},
    };
    installSpillPolicy(spill, ctx, {maxInlineTokens: budget, structuralPreviewTokens}, estimateContent, () => true);
    for (const item of spillCases()) {
      const content = [{type: 'text', text: item.text}];
      const canonical = Object.freeze({stdout: item.text, exitCode: 0});
      const exec = {name: 'bash', callId: 'call-' + item.id,
        agent: {session: {header: {id: 'session-synthetic'}}}};
      const result = {value: canonical, content, isError: false};
      const decision = await hooks.get('tools/post-execute')(exec, result, async () => ({kind: 'accept'}));
      assert.equal(decision.kind, 'accept');
      assert.equal(result.value, canonical);
      assert.equal(Object.hasOwn(decision, 'value'), false);
      assert.deepEqual(content, [{type: 'text', text: item.text}]);
      const preview = decision.content.map(block => block.text).join('');
      const locator = /Full formatted result stored at: (spill:\/\/synthetic\/\d+)\./.exec(preview)?.[1];
      assert.ok(locator, 'Native notice preserves a retrievable locator');
      const full = saved.get(locator);
      assert.equal(full?.content, item.text);
      assert.equal(full.source.callId, exec.callId);
      assert.equal(full.owner.sessionId, 'session-synthetic');
      const evidence = Array.isArray(item.evidence) ? item.evidence : [item.evidence];
      rows.push({id: item.id, budget, structuralPreviewTokens, original_estimated_tokens: estimateContent(content),
        preview_estimated_tokens: estimateContent(decision.content),
        preview_bytes: Buffer.byteLength(preview), full_bytes: Buffer.byteLength(full.content),
        inline_evidence: evidence.filter(value => preview.includes(value)).length,
        evidence_total: evidence.length, full_evidence: evidence.filter(value => full.content.includes(value)).length,
        canonical_value_unchanged: result.value === canonical,
        preview_text: preview,
        estimate_basis: 'native estimator; no model token or answer-quality claim'});
      assert.ok(estimateContent(decision.content) <= budget + structuralPreviewTokens);
    }
    assert.deepEqual(warnings, []);
    // A read result remains under native read pagination, not this spill policy.
    const readResult = {content: [{type: 'text', text: spillCases()[0].text}], isError: false};
    const readDecision = {kind: 'accept'};
    assert.equal(await hooks.get('tools/post-execute')({name: 'read'}, readResult, async () => readDecision), readDecision);
  }
  return rows;
}

if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
  const input = JSON.parse(fs.readFileSync(0, 'utf8'));
  if (!Array.isArray(input.budgets ?? [1024, 2048, 4096]) || (input.budgets?.length ?? 3) > 8)
    throw Error('Supply at most eight budgets.');
  if (input.compare) {
    const baseline = await measureSpill(input.runtimePackage, input.budgets);
    const candidate = await measureSpill(input.runtimePackage, input.budgets, input.structuralPreviewTokens ?? 512);
    for (let index = 0; index < baseline.length; index++) {
      assert.ok(candidate[index].preview_text.startsWith(baseline[index].preview_text), 'Every original preview byte survives');
      candidate[index].native_preview_preserved = true;
    }
    for (const row of [...baseline, ...candidate]) delete row.preview_text;
    process.stdout.write(JSON.stringify({baseline, candidate}) + '\n');
  } else {
    const rows = await measureSpill(input.runtimePackage, input.budgets, input.structuralPreviewTokens);
    for (const row of rows) delete row.preview_text;
    process.stdout.write(JSON.stringify(rows) + '\n');
  }
}
