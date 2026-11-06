// Optional experiment: add bounded source excerpts without removing native text.
const STRUCTURAL_LINE = /^\s*(?:FAILED\b|ERROR\b|WARNING\b|Traceback\b|AssertionError\b|(?:Source|Citation|Correction):)|\b(?:Exception|Error):|https?:\/\/|[\w./-]+:\d+\b/i;

export function additionalExcerpts(original, retained, budget, estimateContent) {
  if (!Number.isSafeInteger(budget) || budget < 1) return undefined;
  if (!original.every(block => block.type === 'text') || !retained.every(block => block.type === 'text')) return undefined;
  if (original.reduce((sum, block) => sum + Buffer.byteLength(block.text, 'utf8'), 0) > 4 * 1024 * 1024) return undefined;
  const source = original.map(block => block.text).join('');
  const preview = retained.map(block => block.text).join('');
  const lines = source.split('\n', 10001);
  if (lines.length > 10000) return undefined;
  const novel = index => index >= 0 && index < lines.length && lines[index].trim().length > 0
    && !preview.includes(lines[index]);
  const structural = [];
  for (let index = 0; index < lines.length; index++)
    if (novel(index) && STRUCTURAL_LINE.test(lines[index])) structural.push(index);
  const priority = new Set();
  // Bound selection work and retain both early failures and later corrections.
  for (let index = 0; index < Math.min(12, structural.length); index++) {
    priority.add(structural[index]);
    priority.add(structural[structural.length - index - 1]);
  }
  // A middle fact may carry no structural label. Include fixed source windows.
  for (const fraction of [.5, .25, .75]) {
    const middle = Math.floor(lines.length * fraction);
    for (const offset of [0, -1, 1, -2, 2]) if (novel(middle + offset)) priority.add(middle + offset);
  }
  const selected = [];
  const format = indices => '\n\nAdditional excerpts from the full stored result (source line numbers):\n'
    + [...indices].sort((left, right) => left - right).map(index => `L${index + 1}: ${lines[index]}`).join('\n');
  for (const index of priority) {
    const candidate = {type: 'text', text: format([...selected, index])};
    if (estimateContent([candidate]) <= budget) selected.push(index);
  }
  return selected.length ? {type: 'text', text: format(selected)} : undefined;
}

export function installSpillPolicy(spill, ctx, {maxInlineTokens, structuralPreviewTokens = 0}, estimateContent, accepts) {
  if (!Number.isSafeInteger(structuralPreviewTokens) || structuralPreviewTokens < 0 || structuralPreviewTokens > 4096)
    throw Error('structuralPreviewTokens must be an integer from 0 to 4096.');
  if (!structuralPreviewTokens) { spill.apply(ctx, {maxInlineTokens}); return; }
  const extend = (original, retained) => {
    try {
      const extra = additionalExcerpts(original, retained, structuralPreviewTokens, estimateContent);
      return extra ? [...retained, extra] : retained;
    } catch {
      // Presentation failures cannot replace a successful native result.
      ctx.logger.warn('Additional tool excerpts unavailable; preserving the native preview.');
      return retained;
    }
  };
  // Wrap only the native registration. Its returned-object identity tells us
  // whether native spilling succeeded; tool text cannot spoof that fact.
  const view = {get: ctx.get.bind(ctx), logger: ctx.logger,
    on(name, handler, options) {
      if (name === 'tools/post-execute') return ctx.on(name, async (exec, result, next) => {
        let before;
        const decision = await handler(exec, result, async () => (before = await next()));
        if (!accepts(exec) || decision === before || decision.kind !== 'accept' || !decision.content) return decision;
        const content = extend(before.content ?? result.content, decision.content);
        return content === decision.content ? decision : {...decision, content};
      }, options);
      if (name === 'tools/ptc-dispatch-log') return ctx.on(name, async (dispatch, next) => {
        let original;
        const retained = await handler(dispatch, async () => (original = await next()));
        if (!accepts(dispatch.exec) || retained === original) return retained;
        return extend(original, retained);
      }, options);
      return ctx.on(name, handler, options);
    }};
  spill.apply(view, {maxInlineTokens});
}
