// Exercise the real private WebSocket/stdio bridge without Codex or a model.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const {createRequire} = require('node:module');
const {pathToFileURL} = require('node:url');
const {once} = require('node:events');

const service = path.resolve(__dirname, '../scripts/model_service');
const {WebSocket} = createRequire(path.join(service, 'package.json'))('ws');
const directory = fs.mkdtempSync(path.join(os.tmpdir(), 'qode-control-test-'));
const fake = path.join(directory, 'fake.mjs');
const marker = path.join(directory, 'pid');
fs.writeFileSync(fake, `import fs from 'node:fs';
import readline from 'node:readline';
fs.writeFileSync(process.env.PID_FILE, String(process.pid));
if (process.env.STUBBORN) { process.on('SIGTERM', () => {}); setInterval(() => {}, 1000); }
const input = readline.createInterface({input: process.stdin});
input.on('line', line => {
  const message = JSON.parse(line);
  if (message.method === 'exit') process.exit(7);
  if (message.method === 'oversized') { process.stdout.write('x'.repeat(5 * 1024 * 1024)); return; }
  const reply = JSON.stringify({id:message.id, result:message.params || {}}) + '\\n';
  if (message.method === 'split') {
    process.stdout.write(reply.slice(0, 8));
    setTimeout(() => process.stdout.write(reply.slice(8)), 10);
  } else process.stdout.write(reply);
});
`);

async function connect(socket, options = {}) {
  const client = new WebSocket('ws+unix://' + socket + ':/', options);
  await once(client, 'open');
  return client;
}

async function run() {
  const {serveTerminal, restrictRequest} = await import(pathToFileURL(path.join(service, 'codex_terminal.mjs')));
  for (const method of ['thread/start', 'turn/start']) {
    const result = restrictRequest({id:7, method, params:{environments:[{environmentId:'local'}], input:['preserve'], model:'local'}});
    assert.deepEqual(result.params.environments, []);
    assert.deepEqual(result.params.input, ['preserve']);
    assert.equal(result.params.model, 'local');
  }
  assert.throws(() => restrictRequest({method:'turn/start', params:[]}), /parameters/);
  assert.throws(() => restrictRequest(null), /message/);
  const initialized = restrictRequest({id:1, method:'initialize', params:{capabilities:{experimentalApi:false, optOutNotificationMethods:['noise']}}});
  assert.equal(initialized.params.capabilities.experimentalApi, true);
  assert.deepEqual(initialized.params.capabilities.optOutNotificationMethods, ['noise']);
  const interruption = {id:'cancel', method:'turn/interrupt', params:{threadId:'thread', turnId:'turn'}};
  assert.deepEqual(restrictRequest(structuredClone(interruption)), interruption);
  await assert.rejects(serveTerminal({arguments:['codex'], environment:{}, cwd:directory, socket:'relative'}), /configuration/);

  let index = 0;
  async function exercise(action, environment = {}, messageLimit = 4 * 1024 * 1024) {
    fs.rmSync(marker, {force:true});
    const socket = path.join(directory, 'bridge-' + (++index) + '.sock');
    const close = await serveTerminal({arguments:[process.execPath, fake], environment:{PID_FILE:marker, ...environment}, cwd:directory, socket, messageLimit});
    try {
      assert.equal(fs.statSync(socket).mode & 0o777, 0o600);
      await action(socket, close);
    } finally { await close(); }
    if (fs.existsSync(marker)) assert.throws(() => process.kill(Number(fs.readFileSync(marker)), 0), {code:'ESRCH'});
  }

  await exercise(async socket => {
    await assert.rejects(connect(socket, {origin:'https://untrusted.example'}));
    assert.equal(fs.existsSync(marker), false, 'Rejected Origin must not spawn a backend');
    const client = await connect(socket);
    try {
      const second = connect(socket);
      await assert.rejects(second, /hang up|closed/i);
      for (const message of [{id:1, method:'thread/start', params:{environments:[{}], model:'fixture'}},
                             {id:2, method:'turn/start', params:{input:[{type:'image', url:'data:image/png;base64,AAA='}]}},
                             interruption, {id:3, method:'split', params:{preserved:true}}]) {
        const response = once(client, 'message');
        client.send(JSON.stringify(message));
        const [data] = await response;
        const expected = ['thread/start','turn/start'].includes(message.method)
          ? {...message.params, environments:[]} : message.params;
        assert.deepEqual(JSON.parse(data).result, expected);
      }
    } finally { client.terminate(); }
  });
  await exercise(async socket => {
    const client = await connect(socket);
    const closed = once(client, 'close');
    client.send('not JSON');
    await closed;
  });
  await exercise(async socket => {
    const client = await connect(socket);
    const closed = once(client, 'close');
    client.send(Buffer.from('{}'));
    await closed;
  });
  await exercise(async socket => {
    const client = await connect(socket);
    const closed = once(client, 'close');
    client.send('x'.repeat(5 * 1024 * 1024));
    await closed;
  });
  await exercise(async socket => {
    const client = await connect(socket);
    const closed = once(client, 'close');
    client.send(JSON.stringify({id:1, method:'oversized'}));
    await closed;
  });
  await exercise(async socket => {
    const client = await connect(socket);
    const closed = once(client, 'close');
    client.send(JSON.stringify({id:1, method:'exit'}));
    await closed;
  });
  await exercise(async socket => {
    const client = await connect(socket);
    try {
      const image = 'data:image/png;base64,' + 'A'.repeat(5 * 1024 * 1024);
      const response = once(client, 'message');
      client.send(JSON.stringify({id:1, method:'turn/start', params:{input:[{type:'image', url:image}]}}));
      const [data] = await response;
      assert.equal(JSON.parse(data).result.input[0].url, image, 'Supported attachment transfers can exceed 4 MiB');
    } finally { client.terminate(); }
  }, {}, 64 * 1024 * 1024);
  await exercise(async (socket, close) => {
    const client = await connect(socket);
    const response = once(client, 'message');
    client.send(JSON.stringify({id:1, method:'split', params:{ready:true}}));
    await response;
    const started = Date.now();
    await close();
    assert.ok(Date.now() - started < 5500, 'Shutdown must finish an unresponsive owned backend');
  }, {STUBBORN:'1'});
  console.log('Codex control checks passed: environment policy, protocol preservation, private socket, disconnects, failure and shutdown cleanup');
}

const deadline = setTimeout(() => { throw Error('Control fixture timed out'); }, 12000);
run().finally(() => { clearTimeout(deadline); fs.rmSync(directory, {recursive:true, force:true}); });
