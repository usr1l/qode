// The pinned DSH compactor frames each summary in three parts and prices the whole user message.
// Keep this projection in sync with native framing; DSH still performs the definitive commit check.
const start = 'This is an automatically generated checkpoint condensing an earlier span of the conversation to free up context. '
  + 'Treat the captured context as established background and build on it without restating it. '
  + 'Continue the task directly from the messages that follow, without acknowledging this checkpoint.\n\n<compacted-summary>';

export function completeNativeFrame(blocks) {
  return [{type: 'text', text: start}, ...blocks, {type: 'text', text: '</compacted-summary>'}];
}

export function shadowedRouteTokens(meter, session, messages) {
  const nodes = meter.measure(session).nodes;
  if (!nodes?.length) return;
  // Native automatic and manual selection both shadow a contiguous prefix following the
  // leading system node. Its projection appears in the replay but never contributes to shrink.
  let nodeIndex = 0, messageIndex = 0, total = 0;
  const head = session.eventAt(nodes[0].seq);
  if (head.type === 'system/message') {
    const system = session.deriveEventMessage(head);
    if (system !== null && messages[0] !== system) return;
    messageIndex = system === null ? 0 : 1;
    nodeIndex++;
  }
  for (; nodeIndex < nodes.length && messageIndex < messages.length; nodeIndex++) {
    const {seq, tokens} = nodes[nodeIndex];
    const message = session.deriveEventMessage(session.eventAt(seq));
    if (message === null && tokens === 0) continue;
    if (message !== messages[messageIndex] || !Number.isSafeInteger(tokens) || tokens < 0) return;
    messageIndex++;
    total += tokens;
  }
  if (messageIndex === messages.length && Number.isSafeInteger(total)) return total;
}
