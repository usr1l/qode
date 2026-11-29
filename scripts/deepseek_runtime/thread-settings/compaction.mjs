// Only the native summarizer can grant its current request a maintenance reservation.
import {AsyncLocalStorage} from 'node:async_hooks';
import {createHmac, randomBytes} from 'node:crypto';
import {closeSync, readFileSync} from 'node:fs';
import {link, open, opendir, unlink} from 'node:fs/promises';
import {dirname, join} from 'node:path';
import {earlierCheckpointSource, checkpointInstruction, checkpointReadHint, checkpointSources, checkpointSummary, priorCheckpointRecords} from './checkpoint.mjs';
import {priorBoundaries} from './checkpoint-boundaries.mjs';
import {compactedSequences} from './checkpoint-retrieval.mjs';
import {compactRepeatedObservations} from './checkpoint-observations.mjs';
import {completeNativeFrame, shadowedRouteTokens} from './checkpoint-frame.mjs';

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

const archivePattern = '*-checkpoint-sources.jsonl';

export function sourceStorage(home, writeNativeFile, sessionDir) {
  const root = join(home, 'compaction-sources');
  return {root, async saveTextFile(options) {
    const suffix = '.pending';
    const saved = await writeNativeFile({...options, suggestedName: options.suggestedName + suffix});
    const archive = saved.path.slice(0, -suffix.length);
    const sync = async path => {
      const handle = await open(path, 'r');
      try { await handle.sync(); } finally { await handle.close(); }
    };
    // Publish only complete data so subsequent checkpoints can safely list
    // archives. A failed write may leave a temporary name outside the glob.
    try {
      if (saved.bytes !== Buffer.byteLength(options.content)) throw new Error('Incomplete compaction source archive.');
      await sync(saved.path);
      await link(saved.path, archive);
    } finally {
      await unlink(saved.path);
    }
    for (const path of [dirname(archive), root, home]) await sync(path);
    return {...saved, path: archive};
  }, async archiveLocation(sessionId) {
    const path = sessionDir(root, sessionId);
    let entries;
    try { entries = await opendir(path); }
    catch (error) { if (error.code === 'ENOENT') return undefined; throw error; }
    for await (const entry of entries) {
      if (entry.isFile() && /^[a-f0-9]{12}-checkpoint-sources\.jsonl$/.test(entry.name)) return path;
    }
    return undefined;
  }};
}

function archiveHint(path) {
  return 'Earlier source checkpoints are in ' + JSON.stringify(path)
    + '. Use glob with this directory as path and ' + JSON.stringify(archivePattern)
    + ' as pattern, then read or grep the matching files for source evidence.';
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
    if (typeof message.source?.kind === 'string') source.sourceKind = message.source.kind;
    if (message.toolCallId !== undefined) source.toolCallId = message.toolCallId;
    if (message.role === 'tool' && typeof message.isError === 'boolean') source.isError = message.isError;
    const encoded = JSON.stringify(source);
    // Offsets refer to native read's 1-based lines. Concatenation decodes the
    // original public message exactly, including newlines and Unicode.
    for (const chunk of encoded.match(/[\s\S]{1,1024}/gu) ?? [])
      lines.push(JSON.stringify([sequence, chunk]));
    const sample = visible.find(b => b.type === 'text')?.text?.replace(/\s+/g, ' ').trim() ?? '';
    const excerpt = sample.length <= 136 ? sample : sample.slice(0, 80) + ' … ' + sample.slice(-50);
    const row = {sequence, role: message.role, start, end: lines.length, excerpt};
    if (source.sourceKind) row.sourceKind = source.sourceKind;
    index.push(row);
    if (message.role === 'user' && message.source?.kind === 'user') {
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
  const saved = await maintenance.saveTextFile({root: maintenance.root,
    sessionId: agent.session.id, suggestedName: 'checkpoint-sources.jsonl', content: archive.content});
  signal?.throwIfAborted();
  const requests = [...new Set([archive.userRows[0], archive.userRows.at(-1)])].filter(Boolean)
    .map(row => 'Earlier user message, lines ' + row.start + '-' + row.end + ': ' + JSON.stringify(row.excerpt));
  const text = ['Source-backed checkpoint. The earlier public messages are preserved verbatim as historical evidence.',
    'Read or grep this source when a fact, citation, instruction, or open task is missing: ' + JSON.stringify(saved.path),
    'The message index starts at line ' + archive.indexLine + ' and lists roles, line ranges, and excerpts.',
    archiveHint(dirname(saved.path)),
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
    if (operation.sources) {
      const messages = options.messages.slice();
      messages[messages.length - 1] = {role: 'user', content: [
        {type: 'text', text: checkpointInstruction(operation.sources)},
      ]};
      options = {...options, messages};
    }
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
    let generationInput = input;
    const eligible = settings.distill_checkpoints && compactedSequences(agent.session);
    const inherited = eligible ? priorCheckpointRecords(input.messages, agent.session, eligible) : [];
    if (settings.distill_checkpoints) {
      operation.shadowedTokens = shadowedRouteTokens(view.ctx.tokenMeter, agent.session, input.messages);
      operation.sources = checkpointSources(agent.session, input.messages);
      generationInput = {...input, messages: compactRepeatedObservations(input.messages, agent.session)};
    }
    const price = blocks => view.ctx.tokenMeter.estimateMessage({role: 'user', content: completeNativeFrame(blocks)});
    const compile = (summary, prefix, archiveBlock) => checkpointSummary(summary, operation.sources, inherited, {
      ...(operation.shadowedTokens === undefined ? {} : {
        maxFrameTokens: operation.shadowedTokens - 1,
        priceFrame: blocks => price([...prefix, ...blocks]),
      }),
      archiveBlock, inheritedBoundaries: priorBoundaries(input.messages, agent.session, eligible),
      earlierIds: eligible, earlierSource: id => earlierCheckpointSource(agent.session, eligible, id),
    });
    const archive = async () => {
      archiveAttempted = true;
      const result = await recoveryCheckpoint(input, agent, route, maintenance, signal);
      if (settings.distill_checkpoints) {
        const base = result.summary[0];
        base.text += '\n' + checkpointReadHint;
        // A failed generation supplies no trustworthy narrative or selections. Revalidate
        // evidence against the journal, and pack it beside the required archive locator.
        if (operation.shadowedTokens !== undefined && price([base]) < operation.shadowedTokens)
          result.summary = compile([], [], base);
      }
      return result;
    };
    try {
      if (useArchive) return await archive();
      const result = await engine.summarize.call(view, generationInput, agent, signal);
      // A later model summary can omit an earlier archive path. Reattach the
      // stable directory from private storage before native sizing and commit.
      const location = await maintenance.archiveLocation(agent.session.id);
      const archivePrefix = location ? [{type: 'text', text: archiveHint(location)}] : [];
      const summary = operation.sources ? compile(result.summary, archivePrefix) : result.summary;
      // Keep the exact record block next to the closing tag, as priced above.
      return {...result, summary: operation.sources ? [...archivePrefix, ...summary] : [...summary, ...archivePrefix],
        maxTokens: operation.maximum};
    } catch (error) {
      const incomplete = ['MAX_TOKENS', 'CONTEXT_WINDOW_EXCEEDED', 'EMPTY_RESPONSE'].includes(error.code)
        || error.message === 'summarization produced no text summary content';
      if (signal?.aborted || useArchive || !incomplete) throw error;
      return await archive();
    } finally { operation = undefined; }
  };
}
