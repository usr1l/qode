// A task boundary records what the speaker said changed. Never infer that a
// failed tool call ended an approach, or assign an unstated reason to it.
import {checkpointOriginalMessage} from './checkpoint-original.mjs';

export const boundaryEvent = 'plugin:qode/task-boundary';
const maxChars = 480;
const pageSize = 3;
const heading = 'Recorded task boundaries in reverse conversation order. Quotes are historical statements by the indicated speaker.';
const sentences = new Intl.Segmenter('en', {granularity: 'sentence'});
const derived = new WeakMap();
const stored = new WeakMap();
const patterns = [
  ['abandoned attempt', /^(?:abandoned(?: approach| attempt)?\s*:|(?:we|i|the team) (?:have |had )?(?:abandoned|ruled out|dropped|rejected|stopped using|discarded)\b)/i],
  ['decision', /^(?:decision\s*:|(?:we|i|the team) (?:have |had )?(?:decided|chose|selected|adopted|switched to|reverted to|settled on)\b)/i],
  ['investigation', /^(?:(?:finding|conclusion|investigation result)\s*:|(?:we|i|the investigation|the audit|the analysis) (?:have |had )?(?:concluded|confirmed|established|found)\b)/i],
  ['attempt', /^(?:attempt result\s*:|(?:our|my|the) (?:attempt|trial|experiment|test|pilot)\b.{0,100}?\b(?:failed|succeeded|completed|passed|showed)\b)/i],
];

function textOf(message) {
  return message.content.filter(block => block.type === 'text').map(block => block.text).join('\n');
}

export function taskBoundaries(message) {
  if (!message || !['user', 'assistant'].includes(message.role)) return [];
  if (derived.has(message)) return derived.get(message);
  const marks = [];
  const source = textOf(message);
  let fence;
  for (const line of source.matchAll(/^([^\n]+)/gm)) {
    const text = line[1].trimStart();
    const delimiter = text.match(/^(`{3,}|~{3,})/)?.[1];
    if (delimiter) {
      if (!fence) fence = delimiter;
      else if (delimiter.startsWith(fence)) fence = undefined;
      continue;
    }
    if (fence || text.startsWith('>') || /^(?: {4}|\t)/.test(line[1])) continue;
    for (const {segment, index} of sentences.segment(line[1])) {
      const statement = segment.trim().replace(/^(?:[-*] |\d+\. )/, '');
      if (statement.endsWith('?')) continue;
      const kind = patterns.find(([, pattern]) => pattern.test(statement))?.[0];
      if (!kind) continue;
      const offset = line.index + index + segment.indexOf(statement);
      let quote = statement;
      // Include the next sentence when it explicitly supplies the rationale.
      // Preserve the original spaces or line break so its offset stays exact.
      const following = source.slice(offset + statement.length, offset + statement.length + maxChars);
      const reason = /^([ \t]*\n? {0,3})(?=(?:reason\s*:|rationale\s*:|because\b|the reason\b|this was because\b|it (?:failed|lost|lacked|could not|couldn't|would|was)\b))/i.exec(following);
      if (reason) {
        const nextLine = following.slice(reason[0].length).split('\n', 1)[0];
        const nextSentence = sentences.segment(nextLine).containing(0);
        if (nextSentence) quote += reason[0] + nextSentence.segment.trimEnd();
      }
      if (quote.length > maxChars) {
        const end = /[\uD800-\uDBFF]/.test(quote[maxChars - 1]) ? maxChars - 1 : maxChars;
        quote = quote.slice(0, end);
      }
      marks.push({kind, offset, quote});
    }
  }
  derived.set(message, marks);
  return marks;
}

// Keep earlier interpretations/versions on the native timeline. Only store
// ranges and a short quotation, never an additional copy of the conversation.
export function recordTaskBoundary(session, event, append) {
  if (!['user/message', 'assistant/message'].includes(event.type)) return;
  const message = checkpointOriginalMessage(event, session);
  const marks = taskBoundaries(message);
  if (!marks.length) return;
  // DSH prevents re-entrant appends while publishing session/event. A normal
  // subsequent fold can also derive the boundary from its durable original.
  queueMicrotask(() => {
    try { append(session, boundaryEvent, {version: 1, sourceSeq: event.seq, marks}); }
    catch { /* The original remains the source for lookup and compaction. */ }
  });
}

function savedMarks(session) {
  let state = stored.get(session);
  if (!state) {
    state = {cursor: session.inheritedEventCount ?? 0, marks: new Map()};
    stored.set(session, state);
  }
  while (state.cursor < session.seq) {
    const seq = state.cursor++;
    const event = session.eventAt(seq);
    if (event?.type !== boundaryEvent || event.ignorable !== true || event.data?.version !== 1) continue;
    const {sourceSeq, marks} = event.data;
    if (!Number.isSafeInteger(sourceSeq) || sourceSeq < (session.inheritedEventCount ?? 0) || sourceSeq >= seq
        || !Array.isArray(marks)) continue;
    state.marks.set(sourceSeq, marks);
  }
  return state.marks;
}

export function boundaryMarks(session, event) {
  if (!event || !['user/message', 'assistant/message'].includes(event.type)) return [];
  const original = checkpointOriginalMessage(event, session);
  if (!original) return [];
  const saved = savedMarks(session).get(event.seq);
  if (!saved) return taskBoundaries(original);
  const text = textOf(original);
  return saved.filter(mark => patterns.some(([kind]) => kind === mark?.kind)
    && Number.isSafeInteger(mark.offset) && mark.offset >= 0 && typeof mark.quote === 'string'
    && mark.quote.length > 0 && mark.quote.length <= maxChars && text.startsWith(mark.quote, mark.offset));
}

export function visibleBoundary(session) {
  return session.surface.nodes.some(seq => boundaryMarks(session, session.eventAt(seq)).length);
}

export function readBoundaries(session, compacted, query, offset = 0) {
  if (typeof query !== 'string' || !query.trim() || query.length > 256)
    throw new Error('Supply a topic phrase or * for recent task boundaries.');
  if (!Number.isSafeInteger(offset) || offset < 0) throw new Error('Expected a nonnegative boundary result offset.');
  const needle = query.trim().toLowerCase();
  const rows = [];
  let skipped = 0;
  // Native seq is the conversation order, including corrections after resume.
  const eligible = [...new Set([...session.surface.nodes, ...compacted])].sort((a, b) => b - a);
  for (const seq of eligible) {
    const event = session.eventAt(seq);
    const marks = boundaryMarks(session, event);
    for (let i = marks.length - 1; i >= 0; i--) {
      const mark = marks[i];
      if (needle !== '*' && !(mark.kind + ' ' + mark.quote).toLowerCase().includes(needle)) continue;
      if (skipped++ < offset) continue;
      if (rows.length === pageSize) return format(rows) + '\nnext_offset: ' + (offset + pageSize);
      rows.push({source: 'msg:' + seq, role: event.type === 'user/message' ? 'user' : 'assistant',
        kind: mark.kind, offset: mark.offset, quote: mark.quote});
    }
  }
  return rows.length ? format(rows) : 'No task boundaries match this topic and result offset.';
}

function format(rows) {
  return [heading,
    ...rows.map(row => JSON.stringify(row))].join('\n');
}

// Keep the latest verified task transitions available when a later summary
// switches topics. Only reattach quotes reachable in the current native branch.
export function priorBoundaries(messages, session, eligible) {
  const rows = [];
  for (const message of messages) {
    if (message.source?.kind !== 'compact-checkpoint') continue;
    for (const block of message.content) {
      if (block.type !== 'text' || !block.text.startsWith(heading + '\n')) continue;
      for (const line of block.text.split('\n', pageSize + 1).slice(1)) {
        let row;
        try { row = JSON.parse(line); } catch { continue; }
        if (typeof row?.source !== 'string' || !/^msg:(?:0|[1-9]\d*)$/.test(row.source)) continue;
        const seq = Number(row.source.slice(4));
        if (!eligible.has(seq)) continue;
        const event = session.eventAt(seq);
        const mark = boundaryMarks(session, event).find(mark => mark.kind === row.kind
          && mark.offset === row.offset && mark.quote === row.quote);
        if (mark) rows.push({source: row.source, role: event.type === 'user/message' ? 'user' : 'assistant', ...mark});
      }
    }
  }
  return rows;
}

export function recentBoundaryBlock(sources, inherited = []) {
  const recent = [];
  for (let i = sources.length - 1; i >= 0 && recent.length < pageSize; i--) {
    const {message, id} = sources[i];
    for (const mark of taskBoundaries(message).toReversed()) {
      recent.push({source: id, role: message.role, ...mark});
      if (recent.length === pageSize) break;
    }
  }
  const newest = [...recent, ...inherited].sort((a,b) =>
    Number(b.source.slice(4)) - Number(a.source.slice(4)) || b.offset - a.offset);
  const unique = [];
  for (const row of newest) {
    if (!unique.some(other => row.source === other.source && row.offset === other.offset)) unique.push(row);
    if (unique.length === pageSize) break;
  }
  return unique.length ? {type: 'text', text: format(unique)} : undefined;
}
