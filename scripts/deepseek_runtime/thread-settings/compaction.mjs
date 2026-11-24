// Only the native summarizer can grant its current request a maintenance reservation.
import {AsyncLocalStorage} from 'node:async_hooks';
import {createHmac, randomBytes} from 'node:crypto';
import {closeSync, readFileSync} from 'node:fs';
import {open} from 'node:fs/promises';
import {dirname, join} from 'node:path';

const active = new AsyncLocalStorage();
let launchKey;

export function initializeCompactionChannel() {
  const inherited = process.env.QODE_COMPACTION_FD;
  if (inherited === undefined) return;
  delete process.env.QODE_COMPACTION_FD;
  const fd = Number(inherited);
  if (!Number.isSafeInteger(fd) || fd < 3) throw new Error('Invalid compaction channel.');
  try { launchKey = readFileSync(fd); } finally { closeSync(fd); }
  if (launchKey.length !== 32) throw new Error('Invalid compaction channel key.');
}

export function compactionPayload(payload, model) {
  const scope = active.getStore();
  if (!scope || scope.request !== payload.model || model.id !== scope.request || model.provider !== 'qode-local')
    return undefined;
  if (!launchKey) throw new Error('Native compaction channel unavailable. The original history is intact.');
  const nonce = randomBytes(16).toString('hex');
  const {window, inputs} = scope;
  const request = JSON.stringify({...payload, max_tokens: window - inputs});
  const proof = createHmac('sha256', launchKey).update([model.id, window, inputs, nonce, request].join('\n')).digest('hex');
  return {model: model.id, stream: payload.stream, max_tokens: window - inputs,
    _qode_compaction: {context_tokens: window, estimated_input_tokens: inputs, nonce, request, proof}};
}

export function sourceStorage(home, writeNativeFile) {
  return {home, async saveTextFile(options) {
    const saved = await writeNativeFile(options);
    // Flush the private file and its newly created directory entries before DSH
    // commits a durable checkpoint that names it.
    for (const path of [saved.path, dirname(saved.path), options.root, home]) {
      const handle = await open(path, 'r');
      try { await handle.sync(); } finally { await handle.close(); }
    }
    return saved;
  }};
}

// Keep chronological records and stable native file locators. Splitting JSON
// across numbered lines permits bounded native reads, even for a giant web result.
function sourceArchive(messages) {
  const lines = [], index = [], userRows = [];
  for (const message of messages) {
    if (message.role === 'system') continue;
    const visible = message.content.filter(block => !['thinking', 'reasoning', 'redacted-thinking'].includes(block.type));
    if (!visible.length) continue;
    const sequence = index.length + 1, start = lines.length + 1;
    const source = {role: message.role, content: visible};
    if (message.toolCallId !== undefined) source.toolCallId = message.toolCallId;
    const encoded = JSON.stringify(source);
    // Offsets refer to native read's 1-based lines. Concatenation decodes the
    // original public message exactly, including newlines and Unicode.
    for (const chunk of encoded.match(/[\s\S]{1,1024}/gu) ?? [])
      lines.push(JSON.stringify([sequence, chunk]));
    const sample = visible.find(b => b.type === 'text')?.text?.replace(/\s+/g, ' ').trim() ?? '';
    const excerpt = sample.length <= 136 ? sample : sample.slice(0, 80) + ' … ' + sample.slice(-50);
    const row = {sequence, role: message.role, start, end: lines.length, excerpt};
    index.push(row);
    if (message.role === 'user' && (!message.source || message.source.kind === 'user')) {
      const request = sample.length <= 640 ? sample : sample.slice(0, 256) + ' … ' + sample.slice(-350);
      userRows.push({...row, excerpt: request});
    }
  }
  const directory = index.map(row => JSON.stringify(row)).join('\n');
  return {content: lines.join('\n') + '\n' + directory + '\n', indexLine: lines.length + 1, userRows, count: index.length};
}

async function recoveryCheckpoint(input, agent, route, maintenance, signal) {
  signal?.throwIfAborted();
  const archive = sourceArchive(input.messages);
  if (!archive.count) throw new Error('No earlier public messages were available for a recovery checkpoint.');
  const saved = await maintenance.saveTextFile({root: join(maintenance.home, 'compaction-sources'),
    sessionId: agent.session.id, suggestedName: 'checkpoint-sources.jsonl', content: archive.content});
  if (saved.bytes !== Buffer.byteLength(archive.content)) throw new Error('Incomplete compaction source archive.');
  signal?.throwIfAborted();
  const requests = [...new Set([archive.userRows[0], archive.userRows.at(-1)])].filter(Boolean)
    .map(row => 'Earlier user message, lines ' + row.start + '-' + row.end + ': ' + JSON.stringify(row.excerpt));
  const text = ['Source-backed checkpoint. The earlier public messages are preserved verbatim as historical evidence.',
    'Read or grep this source when a fact, citation, instruction, or open task is missing: ' + JSON.stringify(saved.path),
    'The message index starts at line ' + archive.indexLine + ' and lists roles, line ranges, and excerpts.',
    ...requests, 'Continue with the retained conversation and its requested output format.'].join('\n');
  return {provider: route.provider, model: route.model, summary: [{type: 'text', text}]};
}

export function configureSummarizer(view, engine, settings, route, maintenance) {
  // This view is per native operation; snapshots never cross chats or span the next operation.
  let operation, useArchive = false, archiveAttempted = false;
  view.runCompaction = async function(run, signal) {
    try { return await run(); }
    catch (error) {
      // DSH supplies the definitive shrink check, including checkpoint framing
      // and route-specific input pricing. Retry with a different method only.
      let cause = error;
      while (cause && !/^summary is not smaller than the shadowed content \(/.test(cause.message)) cause = cause.cause;
      if (!cause || signal?.aborted || archiveAttempted) throw error;
      useArchive = true;
      return await run();
    }
  };
  view.ctx.llm.stream = function(options) {
    if (!operation || options.purpose !== 'compaction' || options.model !== route.model || options.provider !== route.provider)
      return engine.ctx.llm.stream(options);
    const meter = view.ctx.tokenMeter;
    const measurement = meter.measure(operation.agent.session);
    const envelope = Math.max(0, measurement.totalTokens - measurement.surfaceTokens);
    const inputs = Math.ceil(envelope + options.messages.reduce((n, message) => n + meter.estimateMessage(message), 0));
    const window = settings.effective_context_tokens;
    if (!Number.isSafeInteger(inputs) || inputs < 1) throw new Error('Native compaction input estimate unavailable.');
    if (inputs >= window) throw Object.assign(new Error('Compaction input fills the available chat context.'),
      {code: 'CONTEXT_WINDOW_EXCEEDED'});
    const scope = {window, inputs, request: route.model};
    operation.maximum = window - inputs;
    const upstream = {...options, maxTokens: operation.maximum};
    return (async function* () {
      // Async generators perform the actual dispatch on next(), not on construction.
      const stream = active.run(scope, () => engine.ctx.llm.stream(upstream)[Symbol.asyncIterator]());
      try {
        for (;;) {
          const item = await active.run(scope, () => stream.next());
          if (item.done) return;
          yield item.value;
        }
      } finally { if (stream.return) await active.run(scope, () => stream.return()); }
    })();
  };
  view.summarize = async function(input, agent, signal) {
    operation = {agent};
    const archive = () => {
      archiveAttempted = true;
      return recoveryCheckpoint(input, agent, route, maintenance, signal);
    };
    try {
      if (useArchive) return await archive();
      const result = await engine.summarize.call(view, input, agent, signal);
      return {...result, maxTokens: operation.maximum};
    } catch (error) {
      const incomplete = ['MAX_TOKENS', 'CONTEXT_WINDOW_EXCEEDED'].includes(error.code)
        || error.message === 'summarization produced no text summary content';
      if (signal?.aborted || useArchive || !incomplete) throw error;
      return await archive();
    } finally { operation = undefined; }
  };
}
