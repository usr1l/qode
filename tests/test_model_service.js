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
const fakeSdk = `import fs from 'node:fs';
export class LMStudioClient {
  constructor(options) {
    if (options.baseUrl !== 'ws://127.0.0.1:1234') throw Error('Unexpected endpoint');
    const logger = options.logger;
    this.llm = {
      listLoaded: async () => {
        const rows = JSON.parse(fs.readFileSync('inventory.json', 'utf8'));
        if (rows === 'wait') {
          console.log(JSON.stringify({id: 'checking-inventory'}));
          while (!fs.existsSync('release')) await new Promise(resolve => setTimeout(resolve, 5));
          return [];
        }
        return [...rows.map(info => ({
          getModelInfo: async () => {
            if (info.error) throw Error('Inventory connection lost');
            return info;
          },
          getInstanceProcessingState: async () => ({status: 'idle', queued: 0}),
        })), {getModelInfo: async () => ({identifier: 'remote', deviceIdentifier: 'elsewhere'}),
          getInstanceProcessingState: async () => {throw Error('Remote state must not be queried');}}];
      },
      unload: async (identifier, options) => {
        if (options.deviceIdentifier !== null) throw Error('Expected a local unload');
        fs.appendFileSync('mutations', 'unload ' + identifier + '\\n');
        if (identifier === 'lost') throw Error('Unload connection lost');
      },
      load: async (key, options) => {
        if (options.deviceIdentifier !== null || 'config' in options || 'ttl' in options) throw Error('Unexpected load overrides');
        fs.appendFileSync('mutations', 'load ' + key + '\\n');
        if (key === 'lost') throw Error('Load connection lost');
        if (key === 'reject') throw Error('Insufficient memory');
        options.onProgress(.25);
        if (key === 'wait') {
          await new Promise((resolve, reject) => options.signal.addEventListener('abort', () => {
            this.drain = new Promise(done => setTimeout(done, 80));
            reject(Error('Aborted'));
          }, {once: true}));
        }
        const failMetadata = async () => {
          if (key.startsWith('cancel-')) {
            console.log(JSON.stringify({id: 'reading-' + key}));
            await new Promise(resolve => options.signal.addEventListener('abort', resolve, {once: true}));
            logger.warn('Metadata connection lost');
          }
          throw Error('Metadata unavailable');
        };
        return {
          getModelInfo: async () => {
            if (key.endsWith('info-error')) return failMetadata();
            return {identifier: options.identifier, modelKey: key, deviceIdentifier: null,
              instanceReference: key === 'missing-ref-config-error' ? '' : 'loaded-reference'};
          },
          getLoadConfig: async () => {
            if (key.endsWith('config-error')) return failMetadata();
            return {contextLength: 32768};
          },
        };
      }
    };
  }
  async [Symbol.asyncDispose]() { await this.drain; }
}`;

const local = {identifier: 'local', modelKey: 'old', instanceReference: 'original'};
const setInventory = rows => fs.writeFileSync(path.join(directory, 'inventory.json'), JSON.stringify(rows));

async function testSwitchGuard(send, receive) {
  const mutations = path.join(directory, 'mutations');
  const current = {...local, deviceIdentifier: null};
  const unload = {action: 'unload', identifier: 'local', expected_instance: local};
  const load = {action: 'load', key: 'new', identifier: 'next', expected_instance: null};
  async function run(id, rows, request) {
    setInventory(rows);
    send({id, ...request});
    return receive(id);
  }
  for (const [id, rows, request] of [
    ['replaced', [{...current, instanceReference: 'replacement'}], unload],
    ['changed-key', [{...current, modelKey: 'other', path: 'old'}], unload],
    ['renamed', [{...current, identifier: 'other'}], unload],
    ['wrong-unload', [current], {...unload, identifier: 'other'}],
    ['missing', [], unload],
    ['extra', [current, {...current, identifier: 'extra'}], unload],
    ['unavailable', [{error: true}], unload],
    ['occupied', [current], load],
    ['unknown-device', [local], load],
    ['unavailable-before-load', [{error: true}], load],
  ]) {
    assert.deepEqual((await run(id, rows, request)).result, {outcome: 'inventory_changed'}, id);
  }
  setInventory('wait');
  send({id: 'guarded', ...load});
  await receive('checking-inventory');
  send({id: 'cancel-guard', action: 'cancel', operation_id: 'guarded'});
  assert.equal((await receive('cancel-guard')).result.requested, true);
  fs.writeFileSync(path.join(directory, 'release'), '');
  assert.deepEqual((await receive('guarded')).result, {outcome: 'cancelled', submitted: false});
  assert.equal(fs.existsSync(mutations), false, 'Rejected and cancelled switches must leave models alone');

  assert.deepEqual((await run('exact', [current], unload)).result, {unloaded: 'local'});
  assert.deepEqual((await run('path', [{...current, modelKey: undefined, path: 'old'}], unload)).result, {unloaded: 'local'});
  assert.equal((await run('empty', [], load)).result.outcome, 'loaded');
  assert.deepEqual((await run('standalone', [current], {action: 'unload', identifier: 'local'})).result, {unloaded: 'local'});
  assert.match((await run('lost-unload', [{...current, identifier: 'lost'}],
    {...unload, identifier: 'lost', expected_instance: {...local, identifier: 'lost'}})).error, /connection lost/);
  assert.equal((await run('lost-load', [], {...load, key: 'lost'})).result.outcome, 'unknown');
  assert.deepEqual(fs.readFileSync(mutations, 'utf8').trim().split('\n'),
    ['unload local', 'unload local', 'load new', 'unload local', 'unload lost', 'load lost']);
}

async function testPostLoadMetadata(send, receive) {
  setInventory([]);
  for (const key of ['info-error', 'config-error', 'cancel-info-error', 'cancel-config-error', 'missing-ref-config-error']) {
    send({id: key, action: 'load', key, identifier: 'owned', expected_instance: null});
    if (key.startsWith('cancel-')) {
      await receive('reading-' + key);
      send({id: 'abort-' + key, action: 'cancel', operation_id: key});
      assert.equal((await receive('abort-' + key)).result.requested, true);
    }
    const expected = {outcome: 'unknown'};
    if (key === 'config-error' || key === 'cancel-config-error') {
      expected.info = {identifier: 'owned', modelKey: key, deviceIdentifier: null, instanceReference: 'loaded-reference'};
    }
    assert.deepEqual((await receive(key)).result, expected, key);
  }
}

async function testAdapter() {
  const sdk = path.join(directory, 'node_modules/@lmstudio/sdk');
  fs.mkdirSync(sdk, {recursive: true});
  fs.writeFileSync(path.join(sdk, 'package.json'), JSON.stringify({type: 'module', exports: './index.js'}));
  fs.writeFileSync(path.join(sdk, 'index.js'), fakeSdk);
  fs.copyFileSync(path.join(service, 'service.mjs'), path.join(directory, 'service.mjs'));
  const child = spawn(process.execPath, [path.join(directory, 'service.mjs'), 'http://127.0.0.1:1234/v1'], {cwd: directory});
  const closed = new Promise(resolve => child.once('close', resolve));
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
    setInventory([{...local, deviceIdentifier: null}]);
    send({id: 'processing', action: 'processing'});
    assert.deepEqual((await receive('processing')).result, [{identifier: 'local', status: 'idle', queued: 0}]);
    await testSwitchGuard(send, receive);
    send({id: 'loaded', action: 'load', key: 'success', identifier: 'owned'});
    assert.equal((await receive('loaded')).result.outcome, 'loaded');
    send({id: 'rejected', action: 'load', key: 'reject', identifier: 'owned'});
    assert.equal((await receive('rejected')).result.outcome, 'failed');
    await testPostLoadMetadata(send, receive);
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
    await closed;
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
