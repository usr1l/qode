import {checkpointReadLocator} from './checkpoint-read-locator.mjs';

// Only a native, public append can supply evidence. A user-role message may
// also represent a checkpoint, recalled passage or arbitrary plugin notice.
export function checkpointOriginalMessage(event, session, projected) {
  if (event?.surfaceOp !== 'append' || !Number.isSafeInteger(event.seq) || event.seq < 0
      || event.seq < (session?.inheritedEventCount ?? 0)) return;
  const message = event.type === 'user/message' ? event.data : event.data?.message;
  if (!message || !(
    (event.type === 'user/message' && message.role === 'user' && message.source?.kind === 'user')
    || (event.type === 'assistant/message' && message.role === 'assistant' && message.source?.kind === 'model')
    || (event.type === 'tool/result' && message.role === 'tool' && message.source?.kind === 'tool')
  )) return;
  if (!session) return message;
  if (message.role === 'tool' && event.sourceEventSeqs?.some(seq => {
    const call = session.eventAt(seq);
    return call?.type === 'tool/call' && call.data.callId === message.toolCallId && call.data.name === 'checkpoint_read';
  })) return;

  const visible = projected ?? session.deriveEventMessage(event);
  if (!visible || visible.role !== message.role) return;
  if (visible === message) return message;
  // Projections may redact text. Accept only currently visible blocks that
  // still quote an original block, excluding generated replacement notices.
  const content = visible.content.filter(block => block.type === 'text'
    && message.content.some(original => original.type === 'text' && original.text.includes(block.text)));
  if (content.length) return {...message, content};
}

// This clock dates the conversation entry. Event data may describe another
// date, timezone or duration with a different meaning.
export function journalTime(event) {
  if (!Number.isSafeInteger(event?.time)) return;
  const stamp = new Date(event.time);
  if (Number.isFinite(stamp.getTime())) return stamp.toISOString();
}

export function checkpointOriginal(event, session) {
  const message = checkpointOriginalMessage(event, session);
  if (!message) return;
  const text = message.content.filter(block => block.type === 'text').map(block => block.text).join('\n');
  if (!text.trim()) return;
  const locator = session && checkpointReadLocator(event, session);
  const recordedAtUtc = journalTime(event);
  return {seq: event.seq, role: message.role, text, ...(recordedAtUtc && {recordedAtUtc}),
    ...(message.role === 'tool' && message.isError === true ? {isError: true} : {}),
    ...(locator ? {locator} : {})};
}
