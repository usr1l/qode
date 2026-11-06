// Exercise the real stdio operation lifecycle with an isolated, controlled SDK.
// Projection correctness is covered separately by the captured-wire fixtures.
import assert from 'node:assert/strict';
import {mkdtempSync, mkdirSync, writeFileSync, copyFileSync, rmSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {fileURLToPath} from 'node:url';
import {spawn} from 'node:child_process';
import {createInterface} from 'node:readline';
const root = mkdtempSync(join(tmpdir(), 'qode-token-service-'));
const source = fileURLToPath(new URL('../scripts/model_service/', import.meta.url));
const sdk = join(root, 'node_modules/@lmstudio/sdk');
mkdirSync(sdk, {recursive: true});
writeFileSync(join(sdk, 'package.json'), JSON.stringify({type: 'module', exports: './index.js'}));
writeFileSync(join(sdk, 'index.js'), `
export class LMStudioClient {
  constructor() {
    this.info = {identifier: 'fixture', modelKey: 'fixed', deviceIdentifier: null};
    const model = {
      getModelInfo: async () => this.info,
      getLoadConfig: async () => ({contextLength: 32768}),
      getBasePredictionConfig: async () => ({}),
      getInstanceProcessingState: async () => ({status: 'idle', queued: 0}),
      applyPromptTemplate: async history => history,
      countTokens: async input => {
        if (input === 'failure') throw Error('PRIVATE_SDK_DETAILS');
        if (input === 'stale') this.info.identifier = 'changed';
        if (input === 'wait') {
          process.stderr.write('COUNT_WAITING\\n');
          await new Promise((resolve, reject) => { this.reject = reject; });
        }
        return 173;
      },
    };
    this.llm = {listLoaded: async () => [model]};
  }
  async [Symbol.asyncDispose]() {
    if (this.disposed) throw Error('Duplicate dispose');
    this.disposed = true;
    if (this.reject) {
      this.reject(Error('SDK connection closed'));
      await new Promise(resolve => setTimeout(resolve, 100));
      process.stderr.write('COUNT_DRAINED\\n');
    }
  }
}`);
for (const name of ['service.mjs', 'token_count.mjs']) copyFileSync(join(source, name), join(root, name));
writeFileSync(join(root, 'token_projection.mjs'), `
export const projectCapturedWire = wire => ({history: wire.input, options: {}});
export const projectedGenerationSuffix = rendered => rendered;
`);
const child = spawn(process.execPath, [join(root, 'service.mjs'), 'http://127.0.0.1:1234/v1']);
const records = [], waiters = [];
let stderr = '', ended = false;
const wake = () => { for (const fn of waiters.splice(0)) fn(); };
child.stderr.on('data', data => { stderr += data; wake(); });
createInterface({input: child.stdout}).on('line', line => { records.push(JSON.parse(line)); wake(); });
child.on('close', () => { ended = true; wake(); });
async function until(predicate) {
  const deadline = Date.now() + 3000;
  const timer = setTimeout(wake, 3000);
  try {
    while (!predicate()) {
      assert.ok(!ended && Date.now() < deadline, 'Missing SDK lifecycle evidence');
      await new Promise(resolve => waiters.push(resolve));
    }
  } finally { clearTimeout(timer); }
}
const send = value => child.stdin.write(JSON.stringify(value) + '\n');
async function receive(id) {
  await until(() => records.some(row => row.id === id));
  return records.splice(records.findIndex(row => row.id === id), 1)[0];
}
async function count(id, input) {
  send({id, action: 'token_count', wire: {model: 'fixture', input}});
  return (await receive(id)).result;
}
try {
  assert.equal((await count('success', 'ordinary')).input_tokens, 173);
  assert.deepEqual(await count('stale', 'stale'), {status: 'stale', reason: 'MODEL_CHANGED'});
  assert.deepEqual(await count('failed', 'failure'), {status: 'unavailable', reason: 'SDK_ERROR'});
  send({id: 'waiting', action: 'token_count', wire: {model: 'fixture', input: 'wait'}});
  await until(() => stderr.includes('COUNT_WAITING'));
  send({id: 'status', action: 'processing'});
  assert.deepEqual((await receive('status')).result, [{identifier: 'fixture', status: 'idle', queued: 0}]);
  send({id: 'wrong', action: 'cancel', operation_id: 'another-owner'});
  assert.equal((await receive('wrong')).result.requested, false);
  const started = Date.now();
  send({id: 'cancel', action: 'cancel', operation_id: 'waiting'});
  assert.equal((await receive('cancel')).result.requested, true);
  assert.deepEqual((await receive('waiting')).result, {status: 'cancelled', reason: 'CANCELLED'});
  assert.ok(Date.now() - started >= 80, 'Count response preceded SDK channel disposal');
  await until(() => stderr.includes('COUNT_DRAINED'));
  send({id: 'again', action: 'cancel', operation_id: 'waiting'});
  assert.equal((await receive('again')).result.requested, false);
  assert.equal((await count('after', 'ordinary')).input_tokens, 173);
  assert.ok(!stderr.includes('PRIVATE_SDK_DETAILS'));
  child.stdin.end();
  if (!ended) await new Promise(resolve => child.once('close', resolve));
  assert.equal(child.exitCode, 0);
  console.log('Token count service isolation, stale identity, cancellation and drain passed.');
} finally {
  if (!ended) { child.kill(); await new Promise(resolve => child.once('close', resolve)); }
  rmSync(root, {recursive: true, force: true});
}
