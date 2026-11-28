// Summarization and ordinary request projections leave the native journal intact.
import {createHash} from 'node:crypto';
import {isAbsolute} from 'node:path';
import {researchFeedback} from '../retrieval-policy/policy.mjs';
import {checkpointToolCall} from './checkpoint-read-locator.mjs';

const repeatedReadFeedback = researchFeedback('This local retrieval returned the same evidence as before.');
const localReads = new Set(['read', 'grep', 'glob']);
const digest = value => createHash('sha256').update(value).digest('hex');

function toolResults(messages, session, userBoundaries) {
  const calls = new Map(), matched = new Map();
  const native = new Map();
  if (session) {
    const selected = new Set(messages);
    for (const seq of session.surface.nodes) {
      const event = session.eventAt(seq);
      if (seq < (session.inheritedEventCount ?? 0)) continue;
      if (userBoundaries && event?.type === 'user/message' && event.surfaceOp === 'append' && event.data.source?.kind === 'user'
          && selected.has(event.data) && session.deriveEventMessage(event) === event.data) userBoundaries.add(event.data);
      if (event?.type !== 'tool/result') continue;
      const message = event.data.message;
      if (selected.has(message) && session.deriveEventMessage(event) === message) native.set(message, event);
    }
  }
  for (const message of messages) {
    if (message.role === 'assistant') {
      for (const block of message.content) if (block.type === 'tool-call') calls.set(block.id, block);
    }
    if (message.role !== 'tool') continue;
    const call = calls.get(message.toolCallId);
    calls.delete(message.toolCallId);
    if (!call || typeof call.arguments !== 'string' || !(localReads.has(call.name) || call.name === 'bash'))
      continue;
    const event = native.get(message);
    if (session) {
      const linked = checkpointToolCall(event, session);
      if (!linked || linked.name !== call.name || linked.arguments !== call.arguments) continue;
    }
    matched.set(message, {call, event});
  }
  return matched;
}

function readWindow(message, event) {
  // Validate the actual model-facing body against the persisted native read DTO.
  // Extra warnings, truncated output and third-party decorations stay visible.
  const meta = event?.data.meta;
  if (!meta || typeof meta.path !== 'string' || !isAbsolute(meta.path) || !Array.isArray(meta.lines) ||
      !meta.lines.length || !Number.isSafeInteger(meta.offset) || meta.offset < 1 ||
      !Number.isSafeInteger(meta.totalLines) || message.content.length !== 1) return;
  const end = meta.offset + meta.lines.length - 1;
  if (end > meta.totalLines || meta.lines.some((line, i) => line?.number !== meta.offset + i ||
      typeof line.text !== 'string' || line.text.includes('\n') ||
      /\.\.\. \(line truncated to \d+ chars\)$/.test(line.text))) return;
  const rows = meta.lines.map(line => line.number + ': ' + line.text).join('\n');
  const footer = end === meta.totalLines ? '(End of file - total ' + end + ' lines)'
    : '(Showing lines ' + meta.offset + '-' + end + ' of ' + meta.totalLines + '. Use offset=' + (end + 1) + ' to continue.)';
  if (message.content[0].text !== '<path>' + meta.path + '</path>\n<type>file</type>\n<content>\n'
      + rows + '\n\n' + footer + '\n</content>') return;
  return {meta, end, seq: event.seq};
}

function coveredRead(window, later) {
  if (!later || window.meta.totalLines !== later.meta.totalLines || window.meta.offset < later.meta.offset ||
      window.end > later.end || window.meta.lines.length >= later.meta.lines.length) return;
  const start = window.meta.offset - later.meta.offset;
  if (!window.meta.lines.every((line, i) => line.text === later.meta.lines[start + i].text)) return;
  const version = digest(JSON.stringify(window.meta.lines.map(line => line.text)));
  return 'Successful read of ' + JSON.stringify(window.meta.path) + ', lines ' + window.meta.offset + '-' + window.end
    + ' of ' + window.meta.totalLines + '. All rows recur unchanged in msg:' + later.seq
    + '. Observed row text SHA-256 ' + version + '. Original: msg:' + window.seq + '.';
}

function passedManifestCheck(message, event, call) {
  // A normal Bash process exit is not sufficient to establish reproducibility.
  // Only this content-addressed manifest check with exclusively OK rows qualifies.
  const cwd = event?.data.meta?.cwd;
  if (typeof cwd !== 'string' || !isAbsolute(cwd) || message.content.length !== 1 ||
      call.arguments.length > 16384) return;
  let args;
  try { args = JSON.parse(call.arguments); } catch { return; }
  if (typeof args?.command !== 'string' || args.run_in_background === true) return;
  const command = /^set -o pipefail && git cat-file blob ([0-9a-f]{40}|[0-9a-f]{64}) \| sha256sum (?:-c|--check) -$/.exec(args.command);
  const text = message.content[0].text;
  if (!command || !text.endsWith('\n')) return;
  const rows = text.slice(0, -1).split('\n');
  if (!rows.every(row => /^[A-Za-z0-9_.\/-][A-Za-z0-9_.\/ -]*: OK$/.test(row))) return;
  return 'SHA-256 manifest check in ' + JSON.stringify(cwd) + ' reported OK for all ' + rows.length
    + ' entries. Manifest Git blob ' + command[1] + '. Original output: msg:' + event.seq + '.';
}

export function compactRepeatedObservations(messages, session, active, upcomingUser = false) {
  const users = active && new Set();
  const matched = toolResults(messages, session, users);
  const latest = new Map(), windows = new Map();
  let projected, laterUser = upcomingUser;
  for (let i = messages.length - 1; i >= 0; i--) {
    const message = messages[i];
    if (users ? users.has(message) : message.role === 'user' && message.source?.kind === 'user') {
      laterUser = true;
      // Use witnesses within one completed turn. Further tool steps cannot
      // change earlier replacements and invalidate the cached request prefix.
      if (users) { latest.clear(); windows.clear(); }
    }
    if (users && !laterUser) continue;
    const result = matched.get(message);
    if (!result) continue;
    const {call, event} = result;
    const lookup = JSON.stringify([call.name, call.arguments]);
    const path = event?.data.meta?.path;
    if (message.isError || !message.content.length ||
        !message.content.every(b => b.type === 'text' && typeof b.text === 'string')) {
      latest.delete(lookup);
      if (path) windows.delete(path);
      continue;
    }
    let replacement;
    const size = message.content.reduce((sum, block) => sum + block.text.length, 0);
    if (localReads.has(call.name)) {
      const body = JSON.stringify(message.content);
      const same = latest.get(lookup);
      const fingerprint = digest(body);
      if (same?.versions.includes(fingerprint)) {
        replacement = 'Earlier successful ' + call.name + ' repeated verbatim in later tool result '
          + JSON.stringify(same.callId) + (event ? ' (msg:' + same.seq + '). Original: msg:' + event.seq : '')
          + '. Observation SHA-256 ' + fingerprint + '.';
      }
      const window = call.name === 'read' && readWindow(message, event);
      if (!replacement && window) replacement = coveredRead(window, windows.get(path));
      // Keep the newest full witness. An intervening change replaces it, so an
      // A -> B -> A sequence still shows all three observations.
      if (!replacement) {
        const versions = [fingerprint];
        if (message.content.length > 1 && message.content.at(-1).text === repeatedReadFeedback)
          versions.push(digest(JSON.stringify(message.content.slice(0, -1))));
        latest.set(lookup, {callId: message.toolCallId, seq: event?.seq, versions});
        if (window) windows.set(path, window);
        else if (path) windows.delete(path);
      }
    } else if (laterUser && call.name === 'bash' && size >= 512) {
      replacement = passedManifestCheck(message, event, call);
    }
    if (replacement && size >= 512 && replacement.length < size) {
      if (active) active.set(event.seq, {message, replacement});
      else {
        projected ??= [...messages];
        projected[i] = {...message, content: [{type: 'text', text: replacement}]};
      }
    }
  }
  return projected ?? messages;
}

// The native adapter freezes requests before llm/stream. Match each approved
// tool observation again at the existing private provider payload boundary.
const activeViews = new WeakMap(), upcomingViews = new WeakMap();
export function activeObservations(session, upcomingUser = false) {
  if (typeof session?.deriveMessages !== 'function' || !session.surface?.nodes?.length) return new Map();
  const nodes = session.surface.nodes, generation = session.surface.replaceGeneration;
  // Additional steps in the open turn cannot change a completed turn's mask.
  const last = upcomingUser ? nodes.at(-1) : nodes.findLast(seq => {
    const e = session.eventAt(seq);
    return e?.type === 'user/message' && e.surfaceOp === 'append' && e.data.source?.kind === 'user';
  });
  const cache = upcomingUser ? upcomingViews : activeViews;
  const cached = cache.get(session);
  if (cached && cached.last === last && cached.generation === generation) return cached.observations;
  const observations = new Map();
  compactRepeatedObservations(session.deriveMessages(), session, observations, upcomingUser);
  cache.set(session, {last, generation, observations});
  return observations;
}

export function projectObservationPayload(payload, observations) {
  if (!observations?.size || !Array.isArray(payload.messages)) return payload;
  const byId = new Map(), counts = new Map();
  for (const {message, replacement} of observations.values()) {
    const id = message.toolCallId;
    byId.set(id, byId.has(id) ? null : {original:message.content.map(b => b.text).join(''), replacement});
  }
  for (const m of payload.messages) if (m.role === 'tool' && byId.has(m.tool_call_id)) {
    counts.set(m.tool_call_id, (counts.get(m.tool_call_id) ?? 0) + 1);
  }
  let messages;
  for (const [i, m] of payload.messages.entries()) {
    if (m.role !== 'tool' || counts.get(m.tool_call_id) !== 1) continue;
    const entry = byId.get(m.tool_call_id);
    if (!entry || m.content !== entry.original) continue;
    messages ??= [...payload.messages];
    messages[i] = {...m,content:entry.replacement};
  }
  return messages ? {...payload,messages} : payload;
}
