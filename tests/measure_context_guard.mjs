// Offline paired guard benchmark with the pinned native token meter, no server.
import fs from 'node:fs';
import {createRequire} from 'node:module';
import {pathToFileURL} from 'node:url';
import {performance} from 'node:perf_hooks';

const input = JSON.parse(fs.readFileSync(0, 'utf8'));
const require = createRequire(input.runtimePackage);
const {TokenMeter} = await import(pathToFileURL(require.resolve('@deepseek-ai/dsh-token-meter')));
const modules = await Promise.all([input.baselineModule, input.candidateModule].map(path => import(pathToFileURL(path))));
const median = values => [...values].sort((a, b) => a - b)[Math.floor(values.length / 2)];
const results = [];
for (const nodeCount of [16, 128, 1024]) {
  const events = [{type: 'request/header', seq: 0, data: {header: {
    config: {provider: 'qode-local', model: 'fixture'}, tools: []}}},
    ...Array.from({length: nodeCount}, (_, index) => ({type: 'user/message', surfaceOp: 'append', seq: index + 1,
      data: {role: 'user', content: [{type: 'text', text: 'Calibration text. '.repeat(8)}], source: {kind: 'user'}}}))];
  const session = {id: 'fixture', seq: events.length, eventAt: index => events[index], surface: {replaceGeneration: 0}};
  const meter = Object.create(TokenMeter.prototype);
  meter.states = new WeakMap(); meter.ctx = {get() { return undefined; }};
  meter.measure(session); // Fill native immutable node estimates before pairing.
  let count = 0;
  const engine = {ctx: {tokenMeter: {measure(...args) { count++; return meter.measure(...args); }}}};
  const agent = {session};
  const snapshot = {settings: {effective_context_tokens: 262144, max_output_tokens: 512}};
  const guards = modules.map(module => module.createContextGuard({getAgent: () => agent,
    getBinding: () => 'a'.repeat(64), getSnapshot: () => snapshot, getEngine: () => engine, isAgentRequest: () => true,
    compact() { throw new Error('This benchmark must not compact.'); }}));
  const samples = [[], []], counts = [[], []];
  for (let repetition = -6; repetition < 40; repetition++) {
    for (const index of repetition % 2 ? [0, 1] : [1, 0]) {
      count = 0;
      const started = performance.now();
      await Array.fromAsync(guards[index].stream({provider: 'qode-local', sessionId: 'fixture'},
        async function* () { yield {type: 'finish', reason: {kind: 'stop'}}; }));
      if (repetition >= 0) { samples[index].push(performance.now() - started); counts[index].push(count); }
    }
  }
  results.push({nodes: nodeCount, repetitions: samples[0].length,
    baseline_median_ms: median(samples[0]), candidate_median_ms: median(samples[1]),
    baseline_measure_calls: [...new Set(counts[0])], candidate_measure_calls: [...new Set(counts[1])],
    baseline_range_ms: [Math.min(...samples[0]), Math.max(...samples[0])],
    candidate_range_ms: [Math.min(...samples[1]), Math.max(...samples[1])]});
}
process.stdout.write(JSON.stringify(results) + '\n');
