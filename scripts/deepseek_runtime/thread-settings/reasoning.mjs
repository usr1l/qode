import {compactionPayload} from './compaction.mjs';
import {AsyncLocalStorage} from 'node:async_hooks';

const requests = new AsyncLocalStorage();
export const reasoningPayloadKey = Symbol.for('qode.reasoningPayload');

// Called by pi-ai's onPayload hook for the private local provider.
export function reasoningPayload(payload, model) {
  const scope = requests.getStore();
  if (!scope) return undefined;
  if (model.provider !== 'qode-local' || model.id !== scope.model || payload.model !== scope.model)
    throw new Error('The loaded model changed before the request could be sent.');
  const bound = {...(compactionPayload(payload, model) ?? payload), _qode_model_binding: scope.binding};
  if (scope.tokens === undefined) return bound;
  if (payload.reasoning_effort !== 'medium' || !Number.isSafeInteger(payload.max_tokens)
      || scope.tokens >= payload.max_tokens)
    throw new Error('The model request cannot apply this thinking budget and still leave room for output.');
  return {...bound, thinking_budget_tokens: scope.tokens};
}

export async function* streamWithLocalSettings(model, binding, tokens, next) {
  if (!binding && !requests.getStore()) {
    yield* next();
    return;
  }
  // An auxiliary call keeps its own identity without inheriting its caller's
  // budget. A different provider must mask the entire local request scope.
  const scope = binding ? {model, binding, tokens} : undefined;
  const stream = requests.run(scope, () => next()[Symbol.asyncIterator]());
  let done = false;
  try {
    while (true) {
      const item = await requests.run(scope, () => stream.next());
      if (item.done) {
        done = true;
        return;
      }
      yield item.value;
    }
  } finally {
    if (!done && stream.return) await requests.run(scope, () => stream.return());
  }
}
