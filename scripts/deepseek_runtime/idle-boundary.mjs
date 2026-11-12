// Read native state without cancelling, repairing or discarding pending work.
export function assertIdleBoundary(agent) {
  if (agent.status !== 'idle' || agent.inbox?.nextTurn.length || agent.inbox?.nextStep.length)
    throw new Error('This command requires an idle conversation with no queued work.');
  const pending = new Set();
  let ended = false;
  for (let index = agent.session.seq - 1, inspected = 0; index >= 0; index--, inspected++) {
    if (inspected >= 4096) throw new Error('Cannot establish a safe idle boundary from the recent native events.');
    const event = agent.session.eventAt(index);
    if (!event) throw new Error('The native session event sequence is incomplete.');
    if (event.type === 'turn/end') ended = true;
    if (event.type === 'tool/result') pending.add(event.data.message.toolCallId);
    if (event.type === 'tool/call' && !pending.has(event.data.callId))
      throw new Error('A native tool call is still pending; resume it before changing context or tool groups.');
    if (event.type === 'turn/start') {
      if (!ended) throw new Error('The native turn is unfinished; resume it before using this command.');
      break;
    }
  }
}
