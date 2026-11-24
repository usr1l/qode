import {compactionPayload} from './compaction.mjs';
import {AsyncLocalStorage} from 'node:async_hooks';

const budgets = new AsyncLocalStorage();
export const reasoningPayloadKey = Symbol.for('qode.reasoningPayload');

// Called by pi-ai's onPayload hook for the private local provider.
export function reasoningPayload(payload, model) {
  const maintenance = compactionPayload(payload, model);
  if (maintenance) return maintenance;
  const scope = budgets.getStore();
  if (!scope) return undefined;
  if (model.provider !== 'qode-local' || model.id !== scope.model || payload.model !== scope.model)
    throw new Error('The loaded model changed before the thinking budget could be applied.');
  if (payload.reasoning_effort !== 'medium' || !Number.isSafeInteger(payload.max_tokens)
      || scope.tokens >= payload.max_tokens)
    throw new Error('The model request cannot apply this thinking budget and still leave room for output.');
  return {...payload, thinking_budget_tokens: scope.tokens};
}

export async function* streamWithReasoningBudget(model, tokens, next) {
  if (tokens === undefined && !budgets.getStore()) {
    yield* next();
    return;
  }
  // Nested auxiliary requests may be created while an agent request is
  // streaming. An unbudgeted request must mask its caller's scope.
  const scope = tokens === undefined ? undefined : {model, tokens};
  const stream = budgets.run(scope, () => next()[Symbol.asyncIterator]());
  let done = false;
  try {
    while (true) {
      const item = await budgets.run(scope, () => stream.next());
      if (item.done) {
        done = true;
        return;
      }
      yield item.value;
    }
  } finally {
    if (!done && stream.return) await budgets.run(scope, () => stream.return());
  }
}
