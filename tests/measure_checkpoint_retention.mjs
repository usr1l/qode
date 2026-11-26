// Matched request-level experiment. Model I/O is injected for offline tests.
import {createHash} from 'node:crypto';
import {readFileSync, openSync, writeSync, closeSync} from 'node:fs';
import {createRequire} from 'node:module';
import {request as httpRequest} from 'node:http';
import {isDeepStrictEqual} from 'node:util';
import {pathToFileURL} from 'node:url';
import {checkpointSources, checkpointInstruction, checkpointSummary, priorCheckpointRecords}
  from '../scripts/deepseek_runtime/thread-settings/checkpoint.mjs';
import {compactRepeatedObservations} from '../scripts/deepseek_runtime/thread-settings/checkpoint-observations.mjs';
import {checkpointOriginal} from '../scripts/deepseek_runtime/thread-settings/checkpoint-original.mjs';
import {formatCheckpointPassages, selectCheckpointPassages, readCheckpointSources}
  from '../scripts/deepseek_runtime/thread-settings/checkpoint-retrieval.mjs';

import {checkpointReadSchema} from '../scripts/deepseek_runtime/tool-discovery/checkpoint-read.mjs';

const lookupTool = {type: 'function', function: {
  name: checkpointReadSchema.name, description: checkpointReadSchema.description,
  parameters: {type: 'object', properties: checkpointReadSchema.parameters, additionalProperties: false},
}};

export const fixturePath = new URL('./fixtures/checkpoint_cases.json', import.meta.url);
const block = text => ({type: 'text', text});
const questionMessage = text => ({role: 'user', content: [block(text)]});
const digest = value => createHash('sha256').update(JSON.stringify(value)).digest('hex');

export function fixtureHistory(rounds, distractors = 32) {
  const events = [];
  const chunks = [], boundaries = [];
  function add(role, content, extra = {}) {
    const seq = events.length + 1;
    const kind = {assistant: 'model', user: 'user', tool: 'tool'}[role];
    const message = {role, source: {kind}, content, id: 'fixture-' + seq, ...extra};
    events.push({seq, type: role === 'tool' ? 'tool/result' : role + '/message',
      surfaceOp: 'append', data: role === 'user' ? message : {message}});
    return message;
  }
  for (const [index, round] of rounds.entries()) {
    const messages = [];
    function read(file, text) {
      const id = 'read_' + (events.length + 1);
      const args = JSON.stringify({file_path: file});
      messages.push(add('assistant', [{type: 'tool-call', id, name: 'read', arguments: args}]));
      const invocation = events.length + 1;
      const turn = index + 1, step = messages.length;
      events.push({seq: invocation, type: 'tool/call', data: {name: 'read', callId: id, arguments: args, turn, step}});
      messages.push(add('tool', [block(text)], {toolCallId: id}));
      const result = events.at(-1);
      Object.assign(result.data, {turn, step});
      result.sourceEventSeqs = [invocation];
    }
    for (const [role, value, result] of round) {
      if (role === 'read') read(value, result);
      else messages.push(add(role, [block(value)]));
    }
    // Reproducible background reads put the evidence among competing records.
    // The two identical observations exercise the real compaction projection.
    if (distractors) {
      const notes = Array.from({length: distractors}, (_, i) =>
        'Shelf ' + (i + 1) + ', inventory tag ' + digest([index, i]).slice(0, 12)
        + ', carton seal inspected, transfer ledger countersigned.').join('\n');
      read('stock-' + index + '.txt', notes);
      read('stock-' + index + '.txt', notes);
    }
    chunks.push(messages);
    boundaries.push(events.length);
  }
  return {events, chunks, boundaries};
}

function wire(messages) {
  return messages.map(message => {
    const text = message.content.filter(b => b.type === 'text').map(b => b.text).join('\n');
    const calls = message.content.filter(b => b.type === 'tool-call');
    const result = {role: message.role, content: text};
    if (message.role === 'tool') result.tool_call_id = message.toolCallId;
    if (calls.length) result.tool_calls = calls.map(b => ({
      id: b.id, type: 'function', function: {name: b.name, arguments: b.arguments}}));
    return result;
  });
}

export function score(answer, expected) {
  let parsed;
  try { parsed = JSON.parse(answer); } catch { /* An invalid response earns no fields. */ }
  const fields = Object.fromEntries(Object.entries(expected).map(([key, value]) =>
    [key, parsed !== null && typeof parsed === 'object' && isDeepStrictEqual(parsed[key], value)]));
  return {exact: isDeepStrictEqual(parsed, expected), fields};
}

function cacheCondition(usage) {
  const tokens = usage?.prompt_tokens_details?.cached_tokens ?? usage?.cache_read_input_tokens;
  if (!Number.isSafeInteger(tokens) || tokens < 0) return 'unreported';
  return tokens === 0 ? 'zero-cached-tokens' : 'positive-cached-tokens';
}

function checkpointFrame(blocks) {
  return {role: 'user', source: {kind: 'compact-checkpoint'},
    content: [block('<compacted-summary>'), ...blocks, block('</compacted-summary>')]};
}

// Each resume gets a fresh projection of the checkpoint's shadowed prefix.
// The production reader validates the native summary/replacement linkage.
function lookupSession(originals, frame) {
  const ids = originals.filter(e => e.surfaceOp === 'append').map(e => e.seq);
  const start = ids[0], end = ids.at(-1), summarySeq = end + 1, seq = end + 2;
  const compactionId = 'fixture-checkpoint';
  const events = new Map(originals.map(e => [e.seq, e]));
  events.set(summarySeq, {seq: summarySeq, type: 'compaction/summary',
    data: {compactionId, shadowedRange: {start, end}, shadowedSeqs: ids}});
  events.set(seq, {seq, type: 'user/message', surfaceOp: {op: 'replace', startSeq: start, endSeq: end},
    data: {...frame, source: {...frame.source, compactionId}}, sourceEventSeqs: [...ids, summarySeq]});
  return {inheritedEventCount: 0, surface: {nodes: [seq], replaceGeneration: 1}, eventAt: n => events.get(n),
    deriveEventMessage: e => e.type === 'user/message' ? e.data : e.data.message};
}

async function answerWithLookup(initial, {generate, answerBudget, tool, session, estimate, window}) {
  const messages = [...initial], requests = [], reads = [];
  let reply;
  for (;;) {
    const tools = tool && reads.length < 2 ? [tool] : undefined;
    // Account for the offered schema, complete tool calls and full results.
    const estimated = messages.reduce((n, m) => n + estimate(m), 0)
      + (tools ? estimate(questionMessage(JSON.stringify(tools))) : 0);
    if (estimated + answerBudget > window) throw Error('Continuation exceeds the logical window');
    reply = await generate(wire(messages), answerBudget, tools);
    requests.push({usage: reply.usage, cache: cacheCondition(reply.usage), finish: reply.finish});
    if (!tools || reply.finish !== 'tool_calls' || reply.calls?.length !== 1) break;
    const [call] = reply.calls;
    if (!call.id || call.function?.name !== 'checkpoint_read' || typeof call.function.arguments !== 'string') break;
    let result;
    try { result = readCheckpointSources(session, JSON.parse(call.function.arguments)); }
    catch (error) { result = 'Checkpoint lookup failed. ' + error.message; }
    reads.push({arguments: call.function.arguments, result});
    messages.push({role: 'assistant', content: [{type: 'tool-call', id: call.id,
      name: call.function.name, arguments: call.function.arguments}]},
      {role: 'tool', toolCallId: call.id, content: [block(result)]});
  }
  return {reply, requests, reads};
}

export async function compareCases(cases, {generate, baselineInstruction, estimate, limits, record,
    repeats = 1, distractors = 32, candidateMasking = false}) {
  const {window, checkpoint: budget, answer: answerBudget} = limits;
  // A probe, grade or answer never appears in the rolling history.
  for (const [caseIndex, fixture] of cases.entries()) {
    const {events, chunks, boundaries} = fixtureHistory(fixture.rounds, distractors);
    const session = {surface: {nodes: []},
      deriveEventMessage: e => e.type === 'user/message' ? e.data : e.data.message};
    const arms = caseIndex % 2 ? ['candidate', 'baseline'] : ['baseline', 'candidate'];
    const states = new Map();
    for (const [i, chunk] of chunks.entries()) {
      const past = events.slice(0, boundaries[i]);
      session.surface.nodes = past.filter(e => e.surfaceOp === 'append').map(e => e.seq);
      session.eventAt = n => past[n - 1];
      const eligible = new Set(past.slice(0, boundaries[i - 1] ?? 0).map(e => e.seq));
      const plans = arms.map(arm => {
        const prior = states.get(arm);
        const input = [...(prior ? [prior] : []), ...chunk];
        const sources = checkpointSources(session, input);
        const prefix = arm === 'candidate' && candidateMasking ? compactRepeatedObservations(input) : input;
        const instruction = arm === 'baseline' ? baselineInstruction : checkpointInstruction(sources);
        const messages = [...prefix, questionMessage(instruction)];
        return {arm, input, sources, messages, inputTokens: messages.reduce((n, m) => n + estimate(m), 0)};
      });
      if (i === 0 && !candidateMasking &&
          !isDeepStrictEqual(wire(plans[0].messages.slice(0, -1)), wire(plans[1].messages.slice(0, -1)))) {
        throw Error('First-round evidence differs between arms');
      }
      // Reserve identical output for both requests under the same estimated window.
      const allowance = Math.min(budget, window - Math.max(...plans.map(p => p.inputTokens)));
      if (allowance < 1) throw Error(fixture.id + ' round ' + (i + 1) + ' exceeds the matched input window');
      let failed = false;
      for (const {arm, messages, input, sources, inputTokens} of plans) {
        const started = performance.now();
        const reply = await generate(wire(messages), allowance);
        let checkpoint, error;
        try {
          if (reply.finish !== 'stop' || !reply.text.trim()) throw Error('incomplete generation');
          const blocks = [block(reply.text)];
          checkpoint = checkpointFrame(arm === 'candidate'
            ? checkpointSummary(blocks, sources, priorCheckpointRecords(input, session, eligible)) : blocks);
          if (estimate(checkpoint) > budget) throw Error('serialized checkpoint exceeds the common budget');
        } catch (e) { error = e.message; }
        record({phase: 'compact', case: fixture.id, round: i + 1, arm, original_chunk_sha256: digest(chunk),
          visible_prefix_sha256: digest(wire(messages.slice(0, -1))),
          prompt_sha256: digest(wire(messages)), provider_calls: 1, input_estimate: inputTokens,
          max_tokens: allowance, checkpoint_estimate: checkpoint ? estimate(checkpoint) : null,
          checkpoint_budget: budget, checkpoint: checkpoint?.content, raw_output: reply.text,
          finish: reply.finish, error, usage: reply.usage, wall_ms: performance.now() - started});
        if (error) failed = true;
        else states.set(arm, checkpoint);
      }
      if (failed) {
        const omitted = fixture.probes.slice(i).reduce((sum, probes) => sum + probes.length, 0);
        record({phase: 'pair-incomplete', case: fixture.id, first_unanswered_round: i + 1,
          omitted_probes_per_arm_and_mode: omitted, repeats});
        break;
      }
      for (const [probeIndex, probe] of fixture.probes[i].entries()) {
        const question = questionMessage(probe.q);
        // A literal audit of the artifact precedes fresh-session grading. A
        // paraphrase can pass the answer test while earning no verbatim credit.
        for (const arm of arms) {
          const text = states.get(arm).content.map(part => part.text).join('\n');
          const anchors = probe.anchors ?? [];
          record({phase: 'checkpoint-audit', case: fixture.id, round: i + 1, probe: probeIndex + 1, arm,
            literal_anchors: anchors.map(anchor => ({anchor, present: text.includes(anchor)}))});
        }
        for (const mode of ['checkpoint-only', 'retrieval']) {
          for (const arm of arms) {
            const lookupStart = performance.now();
            const hits = mode === 'retrieval' ? selectCheckpointPassages(past.map(event => checkpointOriginal(event, session)).filter(Boolean), probe.q) : [];
            const passage = formatCheckpointPassages(hits);
            const lookupMs = performance.now() - lookupStart;
            const messages = [states.get(arm), ...(passage ? [questionMessage(passage)] : []), question];
            if (messages.reduce((n, m) => n + estimate(m), 0) + answerBudget > window)
              throw Error('Continuation exceeds the logical window');
            const request = wire(messages);
            for (let repeat = 0; repeat < repeats; repeat++) {
              const started = performance.now();
              const {reply, requests, reads} = await answerWithLookup(messages, {generate, answerBudget,
                tool: mode === 'retrieval' ? lookupTool : undefined, estimate, window,
                session: lookupSession(past, states.get(arm))});
              const elapsed = performance.now() - started + lookupMs;
              const grade = score(reply.finish === 'stop' ? reply.text : '', probe.expected);
              record({phase: 'answer', case: fixture.id, round: i + 1, probe: probeIndex + 1,
                arm, mode, repeat, cache: requests[0].cache, prompt_sha256: digest([request, mode === 'retrieval' ? lookupTool : null]),
                auto_lookups: mode === 'retrieval' ? 1 : 0, tool_calls: reads.length, reads, retrieval_ms: lookupMs, hit_seqs: hits.map(h => h.seq),
                provider_calls: requests.length, max_tokens: answerBudget, requests, finish: reply.finish,
                answer: reply.text, grade, wall_ms: elapsed, time_to_correct_ms: grade.exact ? elapsed : null});
            }
          }
        }
      }
    }
  }
}

// Capture the exact installed baseline directive through its public summarizer
// hook. No source parsing or duplicate copy of the upstream prompt.
export async function nativeDependencies(packagePath) {
  const require = createRequire(packagePath);
  const load = name => import(pathToFileURL(require.resolve('@deepseek-ai/' + name)));
  const [{BasicCompactionEngine}, {TokenMeter}] = await Promise.all([load('dsh-compaction-basic'), load('dsh-token-meter')]);
  const session = {id: 'fixture', requestHeader: () => undefined, toolHistory: () => []};
  let baselineInstruction;
  const ctx = {llm: {async *stream({messages}) {
    baselineInstruction = messages.at(-1).content[0].text;
    yield {type: 'text-delta', index: 0, text: 'capture'};
    yield {type: 'finish', reason: {kind: 'stop'}};
  }}};
  await BasicCompactionEngine.prototype.summarize.call({ctx,
    config: {summarizationProvider: 'fixture', summarizationModel: 'fixture', maxTokens: 1}},
    {messages: []}, {session, options: {}});
  return {baselineInstruction, estimate: msg => TokenMeter.prototype.estimateMessage(msg)};
}

if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
  // The Python launcher supplies the already coordinated loopback relay.
  const config = JSON.parse(readFileSync(0, 'utf8'));
  const cases = JSON.parse(readFileSync(config.fixtures ?? fixturePath, 'utf8'));
  const deps = await nativeDependencies(config.runtime_package);
  const fd = openSync(config.output, 'wx', 0o600);
  const scores = new Map();
  const record = row => {
    writeSync(fd, JSON.stringify(row) + '\n');
    if (row.phase !== 'answer') return;
    const id = JSON.stringify([row.arm, row.mode, row.repeat, row.cache]);
    const group = scores.get(id) ?? {arm: row.arm, mode: row.mode, repeat: row.repeat, cache: row.cache,
      attempted: 0, exact: 0, provider_calls: 0, tool_calls: 0, correct_wall_ms_sum: 0};
    group.attempted++;
    group.exact += Number(row.grade.exact);
    group.provider_calls += row.provider_calls;
    group.tool_calls += row.tool_calls;
    group.correct_wall_ms_sum += row.time_to_correct_ms ?? 0;
    scores.set(id, group);
  };
  async function generate(messages, max_tokens, tools) {
    const body = {messages, max_tokens, model: config.model, temperature: 0.1, reasoning_effort: 'none', stream: false, ...(tools ? {tools} : {})};
    const url = new URL(config.endpoint + '/chat/completions');
    if (url.hostname !== '127.0.0.1' || url.protocol !== 'http:') throw Error('Expected the Qode loopback relay');
    const payload = Buffer.from(JSON.stringify(body));
    const result = await new Promise((resolve, reject) => {
      // An auxiliary generation can take much longer than fetch's header timeout.
      const request = httpRequest(url, {method: 'POST',
        headers: {'content-type': 'application/json', 'content-length': payload.length}}, response => {
        const chunks = [];
        let bytes = 0;
        response.on('error', reject);
        response.on('data', chunk => {
          bytes += chunk.length;
          if (bytes > 8 * 1024 * 1024) response.destroy(Error('Model response exceeds 8 MiB'));
          else chunks.push(chunk);
        });
        response.on('end', () => {
          if (response.statusCode !== 200) return reject(Error('Coordinated relay returned HTTP ' + response.statusCode));
          try { resolve(JSON.parse(Buffer.concat(chunks).toString('utf8'))); } catch (error) { reject(error); }
        });
      });
      request.on('error', reject);
      request.end(payload);
    });
    const choice = result.choices?.[0];
    if (!choice || result.model !== config.model || (!choice.message || (typeof choice.message.content !== 'string' && !Array.isArray(choice.message.tool_calls))))
      throw Error('Missing answer or unexpected model identity');
    return {text: choice.message.content ?? '', calls: choice.message.tool_calls, usage: result.usage ?? null, finish: choice.finish_reason};
  }
  try {
    record({phase: 'start', model: config.model, model_key: config.model_key, physical_identity: config.physical_identity, limits: config.limits,
      fixture_sha256: digest(cases), candidate_masking: config.candidateMasking === true, repeats: config.repeats, baseline_sha256: digest(deps.baselineInstruction),
      temperature: 0.1, reasoning_effort: 'none', estimate_basis: 'native initial heuristic'});
    await compareCases(cases, {...config, ...deps, record, generate});
    record({phase: 'scores', physical_identity_status: 'awaiting-postcheck', planned_probes_per_arm_and_mode_per_repeat: cases.reduce((n, f) =>
      n + f.probes.flat().length, 0), groups: [...scores.values()]});
  } catch (error) {
    record({phase: 'error', error: error.message});
    throw error;
  } finally { closeSync(fd); }
}
