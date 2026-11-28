// The tool result cites its invocation by native event sequence. Call IDs alone
// can repeat between turns; assistant prose and tool output cannot supply a path.
export function checkpointToolCall(event, session) {
  const result = event?.data?.message;
  if (!session || event?.type !== 'tool/result' || event.surfaceOp !== 'append' ||
      result?.role !== 'tool' || result.source?.kind !== 'tool' ||
      event.sourceEventSeqs?.length !== 1) return;
  const [seq] = event.sourceEventSeqs;
  if (!Number.isSafeInteger(seq) || seq < (session.inheritedEventCount ?? 0) || seq >= event.seq) return;
  const call = session.eventAt(seq);
  if (call?.type !== 'tool/call' ||
      typeof result.toolCallId !== 'string' || call.data.callId !== result.toolCallId ||
      (result.source.callId !== undefined && result.source.callId !== result.toolCallId) ||
      !Number.isSafeInteger(call.data.turn) || call.data.turn !== event.data.turn ||
      !Number.isSafeInteger(call.data.step) || call.data.step !== event.data.step ||
      typeof call.data.arguments !== 'string') return;
  return call.data;
}

export function checkpointReadLocator(event, session) {
  const call = checkpointToolCall(event, session);
  if (call?.name !== 'read' || event.data.message.isError || call.arguments.length > 16384) return;
  let args;
  try { args = JSON.parse(call.arguments); } catch { return; }
  if (typeof args?.file_path !== 'string' || !args.file_path.trim() || args.file_path.length > 1024 ||
      /[\u0000-\u001f\u007f]/u.test(args.file_path)) return;
  const locator = {file_path: args.file_path};
  for (const key of ['offset', 'limit']) {
    if (args[key] === undefined) continue;
    if (!Number.isSafeInteger(args[key]) || args[key] < 1) return;
    locator[key] = args[key];
  }
  return locator;
}
