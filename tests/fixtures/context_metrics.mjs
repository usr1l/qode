// Opt-in synthetic experiments only. Observe native ownership without changing it.
import {appendFileSync} from 'node:fs';
export const inject = ['agents', 'tokenMeter'];
export function apply(ctx, config) {
  const pending = new Set();
  const emit = row => appendFileSync(config.path, JSON.stringify(row) + '\n', {mode: 0o600});
  ctx.on('session/event', (_session, event) => {
    if (event.type === 'tool/call') {
      pending.add(event.data.callId);
      emit({type: 'tool_call', call_id: event.data.callId});
    } else if (event.type === 'tool/result' && event.surfaceOp === 'append') {
      pending.delete(event.data.message.toolCallId);
      emit({type: 'tool_result', call_id: event.data.message.toolCallId, failed: event.data.message.isError === true});
    } else if (event.type.startsWith('compaction/')) emit({type: event.type, pending_calls: [...pending]});
  });
  ctx.on('llm/stream', async function* (options, next) {
    const agent = ctx.agents.get(options.sessionId);
    const row = {type: 'request', purpose: options.purpose ?? 'agent',
      native_estimated_tokens: agent ? ctx.tokenMeter.measure(agent.session).totalTokens : null,
      native_messages: options.messages.length, pending_calls: [...pending]};
    for await (const chunk of next()) {
      if (chunk.type === 'finish' && ['QODE_CONTEXT_COMPACTED', 'QODE_CONTEXT_LIMIT'].includes(chunk.reason?.failure?.code))
        row.type = 'guarded_attempt';
      yield chunk;
    }
    emit(row);
  }, {prepend: true});
}
