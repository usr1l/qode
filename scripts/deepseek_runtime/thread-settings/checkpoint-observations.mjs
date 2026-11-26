// Project only the compactor's copy. Native history retains each full observation.
import {createHash} from 'node:crypto';
import {researchFeedback} from '../retrieval-policy/policy.mjs';

const repeatedReadFeedback = researchFeedback('This local retrieval returned the same evidence as before.');
const localReads = new Set(['read', 'grep', 'glob']);

export function compactRepeatedObservations(messages) {
  const calls = new Map();
  const matched = new Map();
  // Only pair a result with its preceding native call. Call IDs can be
  // reused across turns, so a global ID-to-call lookup would be ambiguous.
  for (const message of messages) {
    if (message.role === 'assistant') {
      for (const block of message.content) {
        if (block.type === 'tool-call') calls.set(block.id, block);
      }
    }
    if (message.role !== 'tool') continue;
    const call = calls.get(message.toolCallId);
    calls.delete(message.toolCallId);
    if (!call || message.isError || !localReads.has(call.name) || typeof call.arguments !== 'string') continue;
    if (!message.content.length || !message.content.every(b => b.type === 'text' && typeof b.text === 'string')) continue;
    matched.set(message, call);
  }

  const later = new Map();
  let projected;
  for (let i = messages.length - 1; i >= 0; i--) {
    const message = messages[i], call = matched.get(message);
    if (!call) continue;
    // The retrieval plugin may append this advisory to a later successful read.
    // Keep all earlier content unless the later message repeats it in full.
    const payload = JSON.stringify(message.content);
    if (payload.length < 512) continue;
    const key = blocks => createHash('sha256').update(JSON.stringify([call.name, call.arguments, blocks])).digest('hex');
    const digest = key(message.content);
    const same = later.get(digest);
    if (same !== undefined) {
      const text = 'Earlier successful ' + call.name + ' repeated verbatim in later tool result '
        + JSON.stringify(same) + '. Observation SHA-256 ' + digest + '.';
      if (text.length >= payload.length) continue;
      projected ??= [...messages];
      projected[i] = {...message, content: [{type: 'text', text}]};
    } else {
      later.set(digest, message.toolCallId);
      if (message.content.length > 1 && message.content.at(-1).text === repeatedReadFeedback)
        later.set(key(message.content.slice(0, -1)), message.toolCallId);
    }
  }
  return projected ?? messages;
}
