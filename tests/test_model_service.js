// Exercise the real adapter and preset writer without a model server or GPU.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const {spawn, spawnSync} = require('node:child_process');
const {createInterface} = require('node:readline');
const {createRequire} = require('node:module');

const service = path.resolve(__dirname, '../scripts/model_service');
const {parse, stringify} = createRequire(path.join(service, 'package.json'))('yaml');
const directory = fs.mkdtempSync(path.join(os.tmpdir(), 'qode-model-service-'));
const fakeSdk = `export class LMStudioClient {
  constructor(options) {
    if (options.baseUrl !== 'ws://127.0.0.1:1234') throw Error('Unexpected endpoint');
    this.llm = {
      listLoaded: async () => [
        {getModelInfo: async () => ({identifier: 'local', deviceIdentifier: null}),
         getInstanceProcessingState: async () => ({status: 'idle', queued: 0})},
        {getModelInfo: async () => ({identifier: 'remote', deviceIdentifier: 'elsewhere'}),
         getInstanceProcessingState: async () => {throw Error('Remote state must not be queried');}},
      ],
      load: async (key, options) => {
        if (options.deviceIdentifier !== null || 'config' in options || 'ttl' in options) throw Error('Unexpected load overrides');
        if (key === 'reject') throw Error('Insufficient memory');
        options.onProgress(.25);
        if (key === 'wait') {
          await new Promise((resolve, reject) => options.signal.addEventListener('abort', () => {
            this.drain = new Promise(done => setTimeout(done, 80));
            reject(Error('Aborted'));
          }, {once: true}));
        }
        return {getModelInfo: async () => ({identifier: options.identifier}), getLoadConfig: async () => ({contextLength: 32768})};
      }
    };
  }
  async [Symbol.asyncDispose]() { await this.drain; }
}`;

async function testAdapter() {
  const sdk = path.join(directory, 'node_modules/@lmstudio/sdk');
  fs.mkdirSync(sdk, {recursive: true});
  fs.writeFileSync(path.join(sdk, 'package.json'), JSON.stringify({type: 'module', exports: './index.js'}));
  fs.writeFileSync(path.join(sdk, 'index.js'), fakeSdk);
  for (const name of ['service.mjs', 'token_count.mjs', 'token_projection.mjs'])
    fs.copyFileSync(path.join(service, name), path.join(directory, name));
  const child = spawn(process.execPath, [path.join(directory, 'service.mjs'), 'http://127.0.0.1:1234/v1']);
  const messages = [], waiters = [];
  let errors = '';
  child.stderr.on('data', value => errors += value);
  createInterface({input: child.stdout}).on('line', line => {
    messages.push(JSON.parse(line));
    for (const wake of waiters.splice(0)) wake();
  });
  const send = value => child.stdin.write(JSON.stringify(value) + '\n');
  async function receive(id, event) {
    const timeout = setTimeout(() => { for (const wake of waiters.splice(0)) wake(); }, 2000);
    const deadline = Date.now() + 2000;
    try {
      while (true) {
        const index = messages.findIndex(value => value.id === id && value.event === event);
        if (index >= 0) return messages.splice(index, 1)[0];
        assert.ok(Date.now() < deadline, 'Adapter response missing: ' + errors);
        await new Promise(resolve => waiters.push(resolve));
      }
    } finally { clearTimeout(timeout); }
  }
  try {
    send({id: 'processing', action: 'processing'});
    assert.deepEqual((await receive('processing')).result, [{identifier: 'local', status: 'idle', queued: 0}]);
    send({id: 'loaded', action: 'load', key: 'success', identifier: 'owned'});
    assert.equal((await receive('loaded')).result.outcome, 'loaded');
    send({id: 'rejected', action: 'load', key: 'reject', identifier: 'owned'});
    assert.equal((await receive('rejected')).result.outcome, 'failed');
    send({id: 'waiting', action: 'load', key: 'wait', identifier: 'owned'});
    await receive('waiting', 'progress');
    send({id: 'stale', action: 'cancel', operation_id: 'different'});
    assert.equal((await receive('stale')).result.requested, false);
    const started = Date.now();
    send({id: 'cancel', action: 'cancel', operation_id: 'waiting'});
    assert.equal((await receive('cancel')).result.requested, true);
    assert.equal((await receive('waiting')).result.outcome, 'cancelled');
    assert.ok(Date.now() - started >= 60, 'Cancellation must wait for channel disposal');
  } finally {
    child.stdin.end();
    child.kill();
    await new Promise(resolve => child.once('close', resolve));
  }
}

function testPresets() {
  const models = path.join(directory, 'models'), backups = path.join(directory, 'backups');
  const descriptor = path.join(models, 'qode/example/model.yaml');
  fs.mkdirSync(path.dirname(descriptor), {recursive: true});
  const original = stringify({model: 'qode/example', base: 'owner/model.gguf', customFields: [{key: 'reasoning'}],
    config: {load: {fields: [{key: 'unrelated', value: 7}, {key: 'context', value: 8192}]}}});
  fs.writeFileSync(descriptor, original);
  const input = {models_dir: models, backup_dir: backups, fields: [{key: 'context', value: 32768}],
    presets: [{key: 'qode/example', base: 'owner/model.gguf'}]};
  const run = value => spawnSync(process.execPath, [path.join(service, 'configure_presets.mjs')], {input: JSON.stringify(value), encoding: 'utf8'});
  assert.equal(run(input).status, 0);
  const changed = fs.readFileSync(descriptor, 'utf8'), parsed = parse(changed);
  assert.deepEqual(parsed.customFields, [{key: 'reasoning'}]);
  assert.deepEqual(parsed.config.load.fields, [{key: 'unrelated', value: 7}, {key: 'context', value: 32768}]);
  assert.equal(fs.readFileSync(path.join(backups, fs.readdirSync(backups)[0]), 'utf8'), original);
  assert.equal(run(input).status, 0);
  assert.equal(fs.readFileSync(descriptor, 'utf8'), changed);
  const conflict = structuredClone(input); conflict.presets[0].base = 'different/model.gguf';
  assert.notEqual(run(conflict).status, 0);
  assert.equal(fs.readFileSync(descriptor, 'utf8'), changed);
  const outside = path.join(directory, 'outside'); fs.mkdirSync(outside);
  fs.symlinkSync(outside, path.join(models, 'escaped'));
  const escaped = {...input, presets: [{key: 'escaped/model', base: 'owner/model.gguf'}]};
  assert.notEqual(run(escaped).status, 0);
  assert.deepEqual(fs.readdirSync(outside), []);
}

(async () => {
  try { await testAdapter(); testPresets(); console.log('Model service behavior checks passed'); }
  finally { fs.rmSync(directory, {recursive: true, force: true}); }
})().catch(error => { console.error(error); process.exitCode = 1; });
