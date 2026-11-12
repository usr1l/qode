// Opt-in test observer. No instructions, tool registration or provider mutations.
import {appendFileSync} from 'node:fs';
import {performance} from 'node:perf_hooks';
export const inject = ['agents'];
export function apply(ctx, config) {
  const sessions = new Map(), calls = new Map();
  let sequence = 0;
  const number = id => {
    if (!sessions.has(id)) sessions.set(id, ++sequence);
    return sessions.get(id);
  };
  const emit = row => appendFileSync(config.path, JSON.stringify({at_ms: performance.now(), ...row}) + '\n', {mode: 0o600});
  ctx.on('session/event', (session, event) => {
    const session_number = number(session.id);
    if (event.type === 'turn/start') emit({type: 'turn_start', session_number});
    if (event.type === 'turn/end') {
      const reason = typeof event.data.reason === 'string' ? event.data.reason : event.data.reason?.kind;
      emit({type: 'turn_end', session_number, reason: ['completed', 'error', 'aborted', 'interrupted', 'blocked', 'max-tokens'].includes(reason) ? reason : 'other'});
    }
    if (event.type === 'tool/call') {
      calls.set(event.data.callId, performance.now());
      emit({type: 'tool_start', session_number});
    }
    if (event.type === 'tool/result' && event.surfaceOp === 'append') {
      const started = calls.get(event.data.message.toolCallId);
      calls.delete(event.data.message.toolCallId);
      emit({type: 'tool_end', session_number, failed: event.data.message.isError === true,
        duration_ms: started === undefined ? null : performance.now() - started});
    }
  });
  ctx.on('llm/stream', async function* (options, next) {
    const started = performance.now(), session_number = number(options.sessionId);
    const purpose = options.purpose === undefined ? 'agent' :
      ['compaction', 'session-title'].includes(options.purpose) ? options.purpose : 'other';
    emit({type: 'provider_start', session_number, purpose});
    try { yield* next(); }
    finally { emit({type: 'provider_end', session_number, purpose, duration_ms: performance.now() - started}); }
  }, {prepend: true});
}
