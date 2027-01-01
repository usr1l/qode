// Owned stdio adapter. LM Studio owns load defaults and all inference processes.
import {LMStudioClient} from '@lmstudio/sdk';
import readline from 'node:readline';

const endpoint = new URL(process.argv[2]);
if (!['http:', 'https:'].includes(endpoint.protocol) || endpoint.pathname.replace(/\/$/, '') !== '/v1') throw Error('Expected /v1 endpoint');
endpoint.protocol = endpoint.protocol === 'https:' ? 'wss:' : 'ws:';
endpoint.pathname = '/';
const operations = new Map();
const write = value => process.stdout.write(JSON.stringify(value) + '\n');
const describe = error => String(error?.message || error).slice(0, 1000);
function clientFor(operation) {
  const log = (...args) => {
    const message = args.map(String).join(' ');
    if (/disconnect|connection|socket|transport|closed unexpectedly/i.test(message) && operation) operation.transportError = true;
    process.stderr.write(message.slice(0, 1000) + '\n');
  };
  return new LMStudioClient({baseUrl: endpoint.toString().replace(/\/$/, ''), logger: {debug() {}, info() {}, warn: log, error: log}});
}
async function snapshot(client, {includeConfig = true} = {}) {
  const models = await client.llm.listLoaded();
  const result = await Promise.all(models.map(async model => {
    const info = await model.getModelInfo();
    if (info.deviceIdentifier === null) return includeConfig ? {info, config: await model.getLoadConfig()} : {info};
    if (typeof info.deviceIdentifier !== 'string' || !info.deviceIdentifier) throw Error('Missing model device identity');
    return null;
  }));
  return result.filter(Boolean);
}
async function switchMatches(client, request) {
  const expected = request.expected_instance;
  const rows = await snapshot(client, {includeConfig: false});
  if (request.action === 'load') return expected === null && rows.length === 0;
  if (rows.length !== 1 || !expected || expected.identifier !== request.identifier) return false;
  const {info} = rows[0];
  return [expected.identifier, expected.modelKey, expected.instanceReference].every(value => typeof value === 'string' && value)
    && info.identifier === expected.identifier && (info.modelKey || info.path) === expected.modelKey
    && info.instanceReference === expected.instanceReference;
}
async function handle(request) {
  const {id, action} = request;
  if (!id || typeof action !== 'string') throw Error('Invalid adapter request');
  if (action === 'cancel') {
    const operation = operations.get(request.operation_id);
    operation?.controller.abort();
    return {requested: !!operation};
  }
  const operation = {controller: new AbortController(), transportError: false};
  const client = clientFor(operation);
  let loadCompleted = false;
  if (action === 'load') operations.set(id, operation);
  try {
    if (action === 'estimate') return await client.llm.estimateResourcesUsage(request.key, request.config || {}, {deviceIdentifier: null});
    if (action === 'snapshot') return await snapshot(client);
    if (action === 'processing') {
      const models = await client.llm.listLoaded();
      const rows = await Promise.all(models.map(async model => {
        const info = await model.getModelInfo();
        if (!info || info.deviceIdentifier !== null) return null;
        return {identifier: info.identifier, ...await model.getInstanceProcessingState()};
      }));
      return rows.filter(Boolean);
    }
    if ((action === 'unload' || action === 'load') && Object.hasOwn(request, 'expected_instance')) {
      // The SDK unload RPC takes a name only. Check the exact reference as late as possible.
      const matches = await switchMatches(client, request).catch(() => false);
      if (operation.controller.signal.aborted) return {outcome: 'cancelled', submitted: false};
      if (!matches) return {outcome: 'inventory_changed'};
    }
    if (action === 'unload') {
      await client.llm.unload(request.identifier, {deviceIdentifier: null});
      return {unloaded: request.identifier};
    }
    if (action !== 'load') throw Error('Unknown adapter action');
    let model;
    try {
      model = await client.llm.load(request.key, {
        identifier: request.identifier, deviceIdentifier: null, signal: operation.controller.signal,
        onProgress: progress => write({id, event: 'progress', progress}),
        ...(request.config ? {config: request.config} : {}),
        // No TTL or model fallback. Legacy native presets remain explicit opt-ins.
      });
    } catch (error) {
      if (/disconnect|connection|socket|transport/i.test(describe(error))) operation.transportError = true;
      return {outcome: operation.transportError ? 'unknown' : operation.controller.signal.aborted ? 'cancelled' : 'failed', error: describe(error)};
    }
    // A metadata failure after load resolves cannot establish rejection or cleanup.
    loadCompleted = true;
    let info;
    try {
      info = await model.getModelInfo();
      if (info?.deviceIdentifier !== null || info.identifier !== request.identifier
          || (info.modelKey || info.path) !== request.key
          || typeof info.instanceReference !== 'string' || !info.instanceReference) return {outcome: 'unknown'};
      return {outcome: 'loaded', info, config: await model.getLoadConfig()};
    } catch {
      return info ? {outcome: 'unknown', info} : {outcome: 'unknown'};
    }
  } finally {
    // Under Node this drains open channels. AbortError by itself is not completion.
    try { await client[Symbol.asyncDispose](); }
    finally { operations.delete(id); }
    if (!loadCompleted && operation.controller.signal.aborted && operation.transportError) {
      throw Error('Cancellation transport was interrupted; outcome unknown');
    }
  }
}
readline.createInterface({input: process.stdin, crlfDelay: Infinity}).on('line', line => {
  let request;
  try {
    if (Buffer.byteLength(line) > 65536) throw Error('Request too large');
    request = JSON.parse(line);
    Promise.resolve(handle(request)).then(result => write({id: request.id, result}),
      error => write({id: request.id, error: describe(error)}));
  } catch (error) { write({id: request?.id || null, error: describe(error)}); }
}).on('close', () => { for (const operation of operations.values()) operation.controller.abort(); });
