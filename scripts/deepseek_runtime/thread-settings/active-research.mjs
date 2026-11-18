// Keep exact user-supplied research directions within the current turn when
// pressure compaction replaces them with a summary.
import {isLongResearchRequest} from '../research-plan/scope.mjs';

const MAX_REQUEST_LENGTH = 4096;
const SOURCE = 'qode-active-research-request';
const topLevel = session => session.header.origin !== 'subagent' && session.header.parentSession === undefined;

export function trackActiveResearch(ctx, createUserMessage) {
  const active = new WeakMap();
  ctx.on('session/event', (session, event) => {
    if (!topLevel(session)) return;
    if (event.type === 'turn/start') active.set(session, {turn: event.data.turn});
    if (event.type === 'turn/end') active.delete(session);
    const state = active.get(session);
    if (!state) return;
    if (event.type === 'tool/call' && ['web_fetch', 'web_search', 'update_research_plan'].includes(event.data.name))
      state.research = true;
    if (event.type !== 'user/message' || event.surfaceOp !== 'append' || event.data.source.kind !== 'user') return;
    if (state.receivedUser) {
      state.request = undefined;
      return;
    }
    state.receivedUser = true;
    const parts = event.data.content;
    if (!parts.every(block => block.type === 'text')) return;
    const length = parts.reduce((size, block) => size + block.text.length, Math.max(0, parts.length - 1));
    if (length > MAX_REQUEST_LENGTH) return;
    const text = parts.map(block => block.text).join('\n');
    if (/https?:\/\/[^\s<>]+/i.test(text) || isLongResearchRequest(text)) state.request = {seq: event.seq, text};
  });

  return (session, turn, meter, threshold) => {
    const state = active.get(session);
    const request = state?.request;
    if (!state?.research || state.turn !== turn || !request) return;
    if (session.surface.nodes.includes(request.seq) || session.surface.nodes.includes(request.restoredSeq)) return;
    const message = createUserMessage({content: [{type: 'text',
      text: 'Original user request for this research turn, retained after context compaction.\n\n' + request.text}],
    source: {kind: SOURCE, form: 'notice', summary: 'Retained the original research request'}});
    const proposedTokens = meter.measure(session).totalTokens + meter.estimateMessage(message);
    if (!Number.isFinite(proposedTokens) || proposedTokens >= threshold) return;
    request.restoredSeq = session.append('user/message', message,
      {surfaceOp: 'append', sourceEventSeqs: [request.seq]}).seq;
  };
}
