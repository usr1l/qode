// Matched request-level experiment. Model I/O is injected for offline tests.
import {createHash} from 'node:crypto';
import {execFileSync} from 'node:child_process';
import {readFileSync, openSync, writeSync, closeSync} from 'node:fs';
import {createRequire} from 'node:module';
import {request as httpRequest} from 'node:http';
import {isDeepStrictEqual} from 'node:util';
import {pathToFileURL} from 'node:url';
import {earlierCheckpointSource, checkpointSources, checkpointInstruction, checkpointSummary, priorCheckpointRecords}
  from '../scripts/deepseek_runtime/thread-settings/checkpoint.mjs';
import {priorBoundaries} from '../scripts/deepseek_runtime/thread-settings/checkpoint-boundaries.mjs';
import {compactRepeatedObservations} from '../scripts/deepseek_runtime/thread-settings/checkpoint-observations.mjs';
import {completeNativeFrame} from '../scripts/deepseek_runtime/thread-settings/checkpoint-frame.mjs';
import {checkpointOriginal} from '../scripts/deepseek_runtime/thread-settings/checkpoint-original.mjs';
import {formatCheckpointPassages, selectCheckpointPassages, readCheckpointSources}
  from '../scripts/deepseek_runtime/thread-settings/checkpoint-retrieval.mjs';

import {checkpointReadSchema} from '../scripts/deepseek_runtime/tool-discovery/checkpoint-read.mjs';

function checkpointTool(boundaries) {
  const properties = {...checkpointReadSchema.parameters};
  let description = checkpointReadSchema.description;
  if (!boundaries) {
    delete properties.boundary;
    properties.offset = {type:'integer', description:'Character offset for continuing an exact source read.'};
    description = 'Read original evidence by literal query or msg:N. Continue using next_offset.';
  }
  return {type: 'function', function: {name: checkpointReadSchema.name, description,
    parameters: {type: 'object', properties, additionalProperties: false}}};
}

export const fixturePath = new URL('./fixtures/checkpoint_cases.json', import.meta.url);
const block = text => ({type: 'text', text});
const questionMessage = text => ({role: 'user', content: [block(text)]});
const digest = value => createHash('sha256').update(JSON.stringify(value)).digest('hex');

export function fixtureHistory(rounds, distractors = 32, observationFixtures = false) {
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
    function toolResult(name, input, text, meta) {
      const id = name + '_' + (events.length + 1);
      const args = JSON.stringify(input);
      messages.push(add('assistant', [{type: 'tool-call', id, name, arguments: args}]));
      const invocation = events.length + 1;
      const turn = index + 1, step = messages.length;
      events.push({seq: invocation, type: 'tool/call', data: {name, callId: id, arguments: args, turn, step}});
      messages.push(add('tool', [block(text)], {toolCallId: id}));
      const result = events.at(-1);
      Object.assign(result.data, {turn, step});
      if (meta) result.data.meta = meta;
      result.sourceEventSeqs = [invocation];
    }
    for (const [role, value, result] of round) {
      if (role === 'read') toolResult('read', {file_path: value}, result);
      else messages.push(add(role, [block(value)]));
    }
    // Reproducible background reads put the evidence among competing records.
    // The two identical observations exercise the real compaction projection.
    if (distractors) {
      const notes = Array.from({length: distractors}, (_, i) =>
        'Shelf ' + (i + 1) + ', inventory tag ' + digest([index, i]).slice(0, 12)
        + ', carton seal inspected, transfer ledger countersigned.').join('\n');
      const file = 'stock-' + index + '.txt';
      if (observationFixtures) {
        // Native read windows prove the older range is covered even with
        // different call arguments. Include a later exact duplicate as well.
        for (const [offset, limit] of [[2, 18], [1, 40], [1, 40]]) {
          const all = notes.split('\n');
          const lines = all.slice(offset - 1, offset - 1 + limit).map((text, i) => ({number:offset + i, text}));
          const path = '/fixture/' + file;
          if (!lines.length) continue;
          const end = lines.at(-1).number;
          const footer = end === all.length ? '(End of file - total ' + end + ' lines)'
            : '(Showing lines ' + offset + '-' + end + ' of ' + all.length + '. Use offset=' + (end + 1) + ' to continue.)';
          const rendered = '<path>' + path + '</path>\n<type>file</type>\n<content>\n'
            + lines.map(line => line.number + ': ' + line.text).join('\n') + '\n\n' + footer + '\n</content>';
          toolResult('read', {file_path:path, offset, limit}, rendered,
            {path, offset, totalLines:all.length, lines});
        }
        const names = Array.from({length: 35}, (_, n) => 'inventory/stock-' + index + '-' + n + '.txt');
        const manifest = names.map(name => createHash('sha256').update(name + '\n').digest('hex') + '  ' + name + '\n').join('');
        const oid = createHash('sha1').update('blob ' + Buffer.byteLength(manifest) + '\0' + manifest).digest('hex');
        const command = 'set -o pipefail && git cat-file blob ' + oid + ' | sha256sum --check -';
        const output = names.map(name => name + ': OK\n').join('');
        toolResult('bash', {command, description:'Verify the pinned inventory checksums'}, output,
          {cwd:'/fixture',recording:{status:'completed',detail:'exit code: 0'}});
        messages.push(add('user', [block('The inventory verification is complete. Continue with the existing task.')]));
      } else {
        toolResult('read', {file_path:file}, notes);
        toolResult('read', {file_path:file}, notes);
      }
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

function scoreObject(parsed, expected) {
  const fields = Object.fromEntries(Object.entries(expected).map(([key, value]) =>
    [key, parsed !== null && typeof parsed === 'object' && isDeepStrictEqual(parsed[key], value)]));
  return {exact:isDeepStrictEqual(parsed, expected), fields};
}

export function score(answer, expected) {
  let parsed;
  try { parsed = JSON.parse(answer); } catch { /* Invalid raw JSON earns no strict fields. */ }
  const strict = scoreObject(parsed, expected);
  const fence = /^\x60{3}(?:json)?[ \t]*\r?\n([\s\S]*?)\r?\n\x60{3}$/i.exec(answer.trim());
  const source = fence ? fence[1] : answer;
  if (fence) {
    try { parsed = JSON.parse(source); } catch { parsed = undefined; }
  }
  // JSON.parse keeps the last duplicate key. Such objects cannot establish
  // one unambiguous answer. Track each object's own keys, including nested
  // objects, after JSON.parse has established that the syntax is valid.
  if (parsed && typeof parsed === 'object') {
    const keySets = [];
    let lastString;
    for (const [token] of source.matchAll(/"(?:\\.|[^"\\])*"|[{}\[\]:]/g)) {
      if (token === '{') keySets.push(new Set());
      else if (token === '[') keySets.push(null);
      else if (token === '}' || token === ']') keySets.pop();
      else if (token === ':') {
        const names = keySets.at(-1), name = JSON.parse(lastString);
        if (names.has(name)) { parsed = undefined; break; }
        names.add(name);
      } else lastString = token;
    }
  }
  if (Array.isArray(parsed)) parsed = undefined;
  const semantic = scoreObject(parsed, expected);
  return {...strict, semantic:{...semantic, all_fields_correct:Object.values(semantic.fields).every(Boolean),
    format: parsed && typeof parsed === 'object' ? (fence ? 'single-fenced-object' : 'raw-object') : 'unscorable'}};
}

function cacheCondition(usage) {
  const tokens = usage?.prompt_tokens_details?.cached_tokens ?? usage?.cache_read_input_tokens;
  if (!Number.isSafeInteger(tokens) || tokens < 0) return 'unreported';
  return tokens === 0 ? 'zero-cached-tokens' : 'positive-cached-tokens';
}

function checkpointFrame(blocks) {
  return {role: 'user', source: {kind: 'compact-checkpoint'},
    content: completeNativeFrame(blocks)};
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
    const startedAt = Date.now();
    reply = await generate(wire(messages), answerBudget, tools);
    requests.push({started_at_ms:startedAt, ended_at_ms:Date.now(), response_model: reply.responseModel, usage: reply.usage, cache: cacheCondition(reply.usage), finish: reply.finish});
    if (!tools || reply.finish !== 'tool_calls' || reply.calls?.length !== 1) break;
    const [call] = reply.calls;
    if (!call.id || call.function?.name !== 'checkpoint_read' || typeof call.function.arguments !== 'string') break;
    let result;
    try {
      const args = JSON.parse(call.function.arguments);
      if (args?.boundary !== undefined && !tool.function.parameters.properties.boundary) throw Error('Unsupported lookup option');
      result = readCheckpointSources(session, args);
    }
    catch (error) { result = 'Checkpoint lookup failed. ' + error.message; }
    reads.push({arguments: call.function.arguments, result});
    messages.push({role: 'assistant', content: [{type: 'tool-call', id: call.id,
      name: call.function.name, arguments: call.function.arguments}]},
      {role: 'tool', toolCallId: call.id, content: [block(result)]});
  }
  return {reply, requests, reads};
}

export async function compareCases(cases, {generate, baselineInstruction, estimate, limits, record, physicalFrameTokens,
    repeats = 1, distractors = 32, candidateMasking = false, comparison = 'baseline', observationFixtures = false}) {
  const {window, checkpoint: budget, answer: answerBudget} = limits;
  const priceFrame = blocks => estimate(checkpointFrame(blocks));
  // A probe, grade or answer never appears in the rolling history.
  for (const [caseIndex, fixture] of cases.entries()) {
    const {events, chunks, boundaries} = fixtureHistory(fixture.rounds, distractors, observationFixtures);
    const session = {surface: {nodes: []},
      deriveEventMessage: e => e.type === 'user/message' ? e.data : e.data.message};
    const control = {baseline:'baseline', masking:'candidate-unmasked', boundaries:'candidate-no-boundaries'}[comparison];
    if (!control) throw Error('Unknown comparison');
    const arms = caseIndex % 2 ? ['candidate', control] : [control, 'candidate'];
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
        const masked = candidateMasking && arm !== 'baseline' && arm !== 'candidate-unmasked';
        const prefix = masked ? compactRepeatedObservations(input, session) : input;
        const omitted = prefix.flatMap((msg, k) => msg === input[k] ? [] : [{
          tool_call_id:input[k].toolCallId, replacement:msg.content.map(b => b.text).join('\n')}]);
        const instruction = arm === 'baseline' ? baselineInstruction
          : checkpointInstruction(sources, {boundaries: arm !== 'candidate-no-boundaries'});
        const messages = [...prefix, questionMessage(instruction)];
        const shadowedEstimate = input.reduce((n, m) => n + estimate(m), 0);
        return {arm, input, sources, messages, omitted, shadowedEstimate,
          inputTokens: messages.reduce((n, m) => n + estimate(m), 0)};
      });
      if (i === 0 && !candidateMasking &&
          !isDeepStrictEqual(wire(plans[0].messages.slice(0, -1)), wire(plans[1].messages.slice(0, -1)))) {
        throw Error('First-round evidence differs between arms');
      }
      // Reserve identical output for both requests under the same estimated window.
      const allowance = Math.min(budget, window - Math.max(...plans.map(p => p.inputTokens)));
      // DSH requires the frame to be strictly smaller than the route it shadows.
      // Price the original selected region before masking; use the same ceiling
      // for both arms even when their earlier generated checkpoints differ.
      const frameBudget = Math.min(budget, ...plans.map(p => p.shadowedEstimate - 1));
      if (allowance < 1) throw Error(fixture.id + ' round ' + (i + 1) + ' exceeds the matched input window');
      let failed = false;
      for (const {arm, messages, input, sources, inputTokens, omitted, shadowedEstimate} of plans) {
        const started = performance.now();
        const startedAt = Date.now();
        const reply = await generate(wire(messages), allowance);
        const endedAt = Date.now();
        let checkpoint, error, uncappedEstimate, admittedEstimate, physicalTokens, packing, selection;
        try {
          if (reply.finish !== 'stop' || !reply.text.trim()) throw Error('incomplete generation');
          const blocks = [block(reply.text)];
          const render = price => arm === 'baseline' ? blocks : checkpointSummary(blocks, sources,
            priorCheckpointRecords(input, session, eligible), {boundaries: arm !== 'candidate-no-boundaries',
              inheritedBoundaries: priorBoundaries(input, session, eligible),
              earlierIds: eligible, earlierSource: id => earlierCheckpointSource(session, eligible, id),
              maxFrameTokens: frameBudget, priceFrame: price, onPacking: details => { packing = details; },
              onSelection: details => { selection = details; }});
          let summary = render(priceFrame);
          uncappedEstimate = packing?.tokensBefore ?? priceFrame(summary);
          if (physicalFrameTokens) {
            const count = blocks => physicalFrameTokens(wire([checkpointFrame(blocks)]));
            physicalTokens = count(summary);
            // Repack only when the real tokenizer rejects the estimated frame.
            // This never calls the language model or changes its generation cap.
            if (physicalTokens > frameBudget && arm !== 'baseline') {
              summary = render(blocks => Math.max(priceFrame(blocks), count(blocks)));
              physicalTokens = count(summary);
            }
          }
          const size = priceFrame(summary);
          if (size > frameBudget || physicalTokens > frameBudget)
            throw Error('serialized checkpoint exceeds the common budget');
          admittedEstimate = size;
          checkpoint = checkpointFrame(summary);
        } catch (e) { error = e.message; }
        record({phase: 'compact', case: fixture.id, round: i + 1, arm, original_chunk_sha256: digest(chunk), masked_observations: omitted,
          visible_prefix_sha256: digest(wire(messages.slice(0, -1))),
          prompt_sha256: digest(wire(messages)), provider_calls: 1, input_estimate: inputTokens,
          max_tokens: allowance, checkpoint_uncapped_estimate: uncappedEstimate ?? packing?.tokensBefore ?? null,
          checkpoint_estimate: admittedEstimate ?? null, packing: packing ?? null, selection: selection ?? null,
          checkpoint_budget: frameBudget, configured_checkpoint_budget: budget, physical_frame_tokens: physicalTokens, shadowed_route_estimate: shadowedEstimate,
          started_at_ms:startedAt, ended_at_ms:endedAt, checkpoint: checkpoint?.content, raw_output: reply.text,
          finish: reply.finish, error, response_model: reply.responseModel, usage: reply.usage, wall_ms: performance.now() - started});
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
            const lookupTool = checkpointTool(arm !== 'candidate-no-boundaries');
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
                answer: reply.text, grade, wall_ms: elapsed, time_to_correct_ms: grade.exact ? elapsed : null,
                time_to_semantically_correct_ms: grade.semantic.all_fields_correct ? elapsed : null});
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
  const suite = JSON.parse(readFileSync(config.fixtures ?? fixturePath, 'utf8'));
  const cases = config.case_id ? suite.filter(item => item.id === config.case_id) : suite;
  if (!cases.length || (config.case_id && cases.length !== 1)) throw Error('Unknown or duplicate fixture case');
  const deps = await nativeDependencies(config.runtime_package);
  const fd = openSync(config.output, 'wx', 0o600);
  const scores = new Map();
  const record = row => {
    writeSync(fd, JSON.stringify(row) + '\n');
    if (row.phase !== 'answer') return;
    const id = JSON.stringify([row.arm, row.mode, row.repeat, row.cache]);
    const group = scores.get(id) ?? {arm: row.arm, mode: row.mode, repeat: row.repeat, cache: row.cache,
      attempted: 0, exact: 0, all_fields_correct: 0, provider_calls: 0, tool_calls: 0, correct_wall_ms_sum: 0};
    group.attempted++;
    group.exact += Number(row.grade.exact);
    group.all_fields_correct += Number(row.grade.semantic.all_fields_correct);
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
    if (result.model !== config.model)
      throw Error('Expected response model ' + JSON.stringify(config.model) + ', received ' + JSON.stringify(result.model));
    if (!choice || (!choice.message || (typeof choice.message.content !== 'string' && !Array.isArray(choice.message.tool_calls))))
      throw Error('Missing answer or unexpected model identity');
    return {responseModel: result.model, text: choice.message.content ?? '', calls: choice.message.tool_calls, usage: result.usage ?? null, finish: choice.finish_reason};
  }
  try {
    record({phase: 'start', model: config.model, model_key: config.model_key, physical_identity: config.physical_identity, limits: config.limits,
      fixture_sha256: digest(cases), suite_sha256:digest(suite), case_id: config.case_id ?? null,
      comparison:config.comparison, observation_fixtures:config.observationFixtures, candidate_masking: config.candidateMasking === true, repeats: config.repeats, baseline_sha256: digest(deps.baselineInstruction),
      temperature: 0.1, reasoning_effort: 'none', checkpoint_frame: 'full native preamble and tags', estimate_basis: 'native initial heuristic'});
    const counts = new Map();
    const physicalFrameTokens = config.tokenizer && (messages => {
      const hash = digest(messages);
      if (!counts.has(hash)) {
        const identity = config.physical_identity;
        const input = JSON.stringify({model_instance_id: identity.identifier,
          instance_reference: identity.instance_reference, messages});
        const {script, packagePath, endpoint} = config.tokenizer;
        const raw = execFileSync(process.execPath, [script, packagePath, endpoint],
          {input, encoding:'utf8', timeout:30000, maxBuffer:65536});
        const result = JSON.parse(raw);
        if (result.model_instance_id !== identity.identifier || result.instance_reference !== identity.instance_reference
            || !Number.isSafeInteger(result.tokens) || result.tokens < 1) throw Error('Unverified physical tokenizer count');
        counts.set(hash, result.tokens);
      }
      return counts.get(hash);
    });
    await compareCases(cases, {...config, ...deps, record, generate, physicalFrameTokens});
    record({phase: 'scores', physical_identity_status: 'awaiting-postcheck', planned_probes_per_arm_and_mode_per_repeat: cases.reduce((n, f) =>
      n + f.probes.flat().length, 0), groups: [...scores.values()]});
  } catch (error) {
    record({phase: 'error', error: error.message});
    throw error;
  } finally { closeSync(fd); }
}
