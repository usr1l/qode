// Local Codex control connection. Model traffic still goes through Qode's relay.
import http from 'node:http';
import {spawn} from 'node:child_process';
import fs from 'node:fs';
import readline from 'node:readline';
import path from 'node:path';
import {fileURLToPath} from 'node:url';
import {WebSocketServer} from 'ws';

const MAX_CONFIGURATION = 4 * 1024 * 1024;
const MAX_MESSAGE = 64 * 1024 * 1024; // Matches Qode's model-request transfer limit.

export function restrictRequest(message) {
  if (!message || typeof message !== 'object' || Array.isArray(message)) throw Error('Invalid Codex control message');
  if (['initialize', 'thread/start', 'turn/start'].includes(message.method)
      && message.params != null && (typeof message.params !== 'object' || Array.isArray(message.params))) {
    throw Error('Invalid Codex request parameters');
  }
  if (message.method === 'initialize') {
    message.params = {...message.params, capabilities: {...message.params?.capabilities, experimentalApi: true}};
  }
  if (['thread/start', 'turn/start'].includes(message.method)) {
    message.params = {...message.params, environments: []};
  }
  return message;
}

export async function serveTerminal({arguments: arguments_, environment, cwd, socket, messageLimit = MAX_MESSAGE}) {
  if (!Array.isArray(arguments_) || !arguments_.length || arguments_.some(value => typeof value !== 'string' || value.includes('\0'))
      || !environment || typeof environment !== 'object' || Array.isArray(environment)
      || Object.values(environment).some(value => typeof value !== 'string' || value.includes('\0'))
      || typeof cwd !== 'string' || !path.isAbsolute(cwd) || typeof socket !== 'string' || !path.isAbsolute(socket)
      || !Number.isInteger(messageLimit) || messageLimit < 1 || messageLimit > MAX_MESSAGE) {
    throw Error('Invalid terminal control configuration');
  }
  const server = http.createServer((_request, response) => { response.writeHead(404).end(); });
  const websocket = new WebSocketServer({noServer: true, maxPayload: messageLimit, perMessageDeflate: false});
  const children = new Set();
  const closed = new WeakSet();
  let active = false, closing = false;
  function stop(child) {
    if (child.stopping || closed.has(child)) return;
    child.stopping = true;
    child.stdin.end();
    const terminate = setTimeout(() => child.kill('SIGTERM'), 2000);
    const kill = setTimeout(() => child.kill('SIGKILL'), 4000);
    child.once('close', () => { clearTimeout(terminate); clearTimeout(kill); });
  }
  server.on('upgrade', (request, connection, head) => {
    if (closing || active || request.headers.origin) { connection.destroy(); return; }
    websocket.handleUpgrade(request, connection, head, ws => websocket.emit('connection', ws));
  });
  websocket.on('connection', ws => {
    active = true;
    const child = spawn(arguments_[0], [...arguments_.slice(1), 'app-server', '--listen', 'stdio://'],
      {cwd, env: environment, stdio: ['pipe', 'pipe', 'pipe']});
    children.add(child);
    let pending = [], pendingBytes = 0, failed = false;
    const fail = () => {
      if (failed) return;
      failed = true;
      pending = [];
      pendingBytes = 0;
      child.stdout.pause();
      ws.terminate();
      stop(child);
    };
    ws.on('error', fail);
    child.on('error', fail);
    child.stdin.on('error', fail);
    child.stdout.on('error', fail);
    child.stderr.on('data', () => {}); // Native diagnostics are not protocol frames.
    ws.on('message', (data, binary) => {
      try {
        if (binary) throw Error('Invalid control input');
        const message = restrictRequest(JSON.parse(data.toString()));
        const encoded = JSON.stringify(message) + '\n';
        if (child.stdin.writableLength + Buffer.byteLength(encoded) > messageLimit * 2) throw Error('Excessive control input');
        child.stdin.write(encoded);
      } catch { fail(); }
    });
    child.stdout.on('data', data => {
      if (failed) return;
      let start = 0, end;
      while ((end = data.indexOf(10, start)) !== -1) {
        const part = data.subarray(start, end);
        const size = pendingBytes + part.length;
        if (size > messageLimit || ws.bufferedAmount + size > messageLimit * 2) { fail(); return; }
        const line = pending.length ? Buffer.concat([...pending, part], size) : part;
        pending = [];
        pendingBytes = 0;
        if (line.length && ws.readyState === 1) ws.send(line, {binary: false});
        start = end + 1;
      }
      const part = data.subarray(start);
      pendingBytes += part.length;
      if (pendingBytes > messageLimit) { fail(); return; }
      if (part.length) pending.push(part);
    });
    ws.on('close', () => { stop(child); });
    child.on('close', () => { closed.add(child); children.delete(child); active = false; ws.close(); });
  });
  await new Promise((resolve, reject) => { server.once('error', reject); server.listen(socket, resolve); });
  fs.chmodSync(socket, 0o600);
  let finished;
  return () => finished ||= (async () => {
    closing = true;
    for (const ws of websocket.clients) ws.terminate();
    const exited = [...children].map(child => new Promise(resolve => child.once('close', resolve)));
    for (const child of children) stop(child);
    await new Promise(resolve => server.close(resolve));
    websocket.close();
    await Promise.all(exited);
  })();
}

async function main() {
  const input = readline.createInterface({input: process.stdin});
  let close;
  const terminate = () => { input.close(); close?.(); };
  process.on('SIGTERM', terminate);
  try {
    for await (const line of input) {
      if (line.length > MAX_CONFIGURATION || close) throw Error('Invalid terminal control configuration');
      const configuration = JSON.parse(line);
      close = await serveTerminal(configuration);
      process.stdout.write(JSON.stringify({event: 'ready'}) + '\n');
    }
  } catch (error) {
    process.stdout.write(JSON.stringify({event: 'error', error: String(error.message).slice(0, 1000)}) + '\n');
    process.exitCode = 1;
  } finally {
    input.close();
    await close?.();
    process.off('SIGTERM', terminate);
  }
}

if (process.argv[1] === fileURLToPath(import.meta.url)) main();
