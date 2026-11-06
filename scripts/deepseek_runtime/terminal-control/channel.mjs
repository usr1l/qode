// Dedicated parent-owned socket. Model stdout and tool output are never control input.
import {randomUUID} from 'node:crypto';
import {Socket} from 'node:net';

export const MAX_FRAME_BYTES = 256 * 1024;
const OUTCOMES = new Set(['allowed-once', 'rejected', 'cancelled', 'unavailable']);

export class TerminalControlChannel {
  constructor(socket) {
    this.socket = socket;
    this.pending = new Map();
    this.closed = false;
    this.buffer = Buffer.alloc(0);
    this.abort = new AbortController();
    socket.on('data', chunk => this.receive(chunk));
    socket.on('end', () => this.close());
    socket.on('close', () => this.close());
    socket.on('error', () => this.close());
  }

  static fromEnvironment() {
    const value = process.env.QODE_TERMINAL_CONTROL_FD;
    if (!value || !/^\d+$/.test(value) || !Number.isSafeInteger(Number(value)) || Number(value) < 3)
      throw new Error('Terminal permission control requires its inherited socket.');
    // Remove the discovery hint before native tool processes inherit the environment.
    delete process.env.QODE_TERMINAL_CONTROL_FD;
    return new TerminalControlChannel(new Socket({fd: Number(value), readable: true, writable: true}));
  }

  encode(message) {
    const encoded = Buffer.from(JSON.stringify(message) + '\n');
    if (encoded.length > MAX_FRAME_BYTES) throw new Error('Terminal permission control message exceeds its size limit.');
    return encoded;
  }

  send(message) {
    if (this.closed) return false;
    try {
      const encoded = this.encode(message);
      if (this.socket.writableLength + encoded.length > MAX_FRAME_BYTES * 2) {
        this.close();
        return false;
      }
      this.socket.write(encoded);
      return true;
    } catch {
      this.close();
      return false;
    }
  }

  async sendAndFlush(message) {
    if (this.closed) throw new Error('Terminal permission control disconnected.');
    const encoded = this.encode(message);
    await new Promise((resolve, reject) => this.socket.write(encoded, error => error ? reject(error) : resolve()));
  }

  receive(chunk) {
    if (this.closed) return;
    this.buffer = Buffer.concat([this.buffer, chunk]);
    let newline;
    while ((newline = this.buffer.indexOf(10)) !== -1) {
      if (newline + 1 > MAX_FRAME_BYTES) return this.close();
      const line = this.buffer.subarray(0, newline);
      this.buffer = this.buffer.subarray(newline + 1);
      let message;
      try { message = JSON.parse(line.toString('utf8')); }
      catch { return this.close(); }
      if (!message || typeof message !== 'object' || Array.isArray(message)
          || message.type !== 'approval_response' || typeof message.id !== 'string'
          || !OUTCOMES.has(message.outcome)
          || Object.keys(message).some(key => !['type', 'id', 'outcome'].includes(key))) return this.close();
      // A late duplicate cannot approve any newer request.
      this.pending.get(message.id)?.(message.outcome);
    }
    if (this.buffer.length >= MAX_FRAME_BYTES) this.close();
  }

  request(details, signal) {
    if (signal?.aborted) return Promise.resolve('cancelled');
    if (this.closed || this.pending.size >= 32) return Promise.resolve('unavailable');
    const id = randomUUID();
    return new Promise(resolve => {
      const finish = outcome => {
        if (!this.pending.delete(id)) return;
        signal?.removeEventListener('abort', cancelled);
        this.send({type: 'approval_closed', id, outcome});
        resolve(outcome);
      };
      const cancelled = () => finish('cancelled');
      this.pending.set(id, finish);
      signal?.addEventListener('abort', cancelled, {once: true});
      if (signal?.aborted) return finish('cancelled');
      if (!this.send({...details, type: 'approval', id})) finish('unavailable');
    });
  }

  close() {
    if (this.closed) return;
    this.closed = true;
    this.abort.abort(new Error('Terminal permission control disconnected.'));
    for (const finish of [...this.pending.values()]) finish('unavailable');
    this.buffer = Buffer.alloc(0);
    this.socket.destroy();
  }
}
