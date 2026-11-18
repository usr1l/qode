// Evidence for the opt-in native research trial. Never records transcript text.
import {appendFileSync} from 'node:fs';

export const inject = ['agents'];

export function apply(ctx, {path, launchId}) {
  const emit = row => appendFileSync(path, JSON.stringify({launch_id: launchId, ...row}) + '\n', {mode: 0o600});
  ctx.on('session/event', (session, event) => {
    if (!['compaction/start', 'compaction/summary', 'compaction/end'].includes(event.type)) return;
    emit({type: event.type, session_id: session.id, id: event.data.compactionId, seq: event.seq,
      automatic: event.data.turn != null, failed: event.data.error !== undefined,
      shadowed_tokens: event.data.shadowedTokenCount,
      generation: session.surface.replaceGeneration});
  });
  ctx.on('agent/pre-step', async ({agent}, next) => {
    const {session} = agent;
    const events = [];
    for (let seq = 0; seq < session.seq; seq++) {
      const event = session.eventAt(seq);
      if (event?.type === 'compaction/end' && event.data.error === undefined) events.push(event.data.compactionId);
    }
    if (events.length) emit({type: 'replayed-history', session_id: session.id, events,
      generation: session.surface.replaceGeneration});
    return next();
  });
}
