// Optional Nomic Embed Text v1.5 fallback. The operator owns an already-running
// embedding worker on a private Unix socket. This client never loads models.
import {lstat, realpath} from 'node:fs/promises';
import {request} from 'node:http';
import {basename, dirname, isAbsolute} from 'node:path';
import {passageWindows} from './checkpoint-passages.mjs';

const modelAlias = 'qode-checkpoint-nomic-v1.5';
const modelFilename = 'nomic-embed-text-v1.5.q4_k_m.gguf';
const dimensions = 768;

function jsonRequest(socketPath, path, body, signal) {
  const payload = body && JSON.stringify(body);
  return new Promise((resolve, reject) => {
    const req = request({socketPath, path, agent:false, signal, method:payload ? 'POST' : 'GET',
      headers:payload ? {'Content-Type':'application/json', 'Content-Length':Buffer.byteLength(payload)} : {}}, res => {
      if (res.statusCode !== 200) {
        res.destroy();
        reject(new Error('Embedding worker unavailable.'));
        return;
      }
      res.on('error', reject);
      const chunks = [];
      let length = 0;
      res.on('data', chunk => {
        length += chunk.length;
        if (length > 512 * 1024) res.destroy(new Error('Embedding worker response too large.'));
        else chunks.push(chunk);
      });
      res.on('end', () => {
        try { resolve(JSON.parse(Buffer.concat(chunks).toString('utf8'))); }
        catch (error) { reject(error); }
      });
    });
    req.on('error', reject);
    req.end(payload);
  });
}

export function checkpointSemanticClient(socketPath) {
  if (typeof socketPath !== 'string' || !isAbsolute(socketPath) || !socketPath.endsWith('.sock')
      || typeof process.getuid !== 'function') return;
  const sessions = new WeakMap();
  return async (inputs, signal, session) => {
    if (!Array.isArray(inputs) || inputs.length < 3 || inputs.length > 97
        || typeof inputs[0] !== 'string' || !inputs[0].startsWith('search_query: ') || inputs[0].length > 2062
        || inputs.slice(1).some(text => typeof text !== 'string' || !text.startsWith('search_document: ') || text.length > 657))
      throw new Error('Invalid checkpoint embedding batch.');
    const deadline = AbortSignal.timeout(30000);
    const stop = signal ? AbortSignal.any([deadline, signal]) : deadline;
    const parent = dirname(socketPath);
    const [directory, socket, resolved] = await Promise.all([lstat(parent), lstat(socketPath), realpath(socketPath)]);
    const owner = process.getuid();
    if (resolved !== socketPath || !directory.isDirectory() || directory.uid !== owner || (directory.mode & 0o077)
        || !socket.isSocket() || socket.uid !== owner) throw new Error('Embedding socket must be private and user owned.');
    const props = await jsonRequest(socketPath, '/props', undefined, stop);
    if (props.model_alias !== modelAlias || typeof props.model_path !== 'string'
        || basename(props.model_path).toLowerCase() !== modelFilename || props.is_sleeping !== false)
      throw new Error('Expected a running Nomic Embed Text v1.5 Q4_K_M worker.');
    const identity = [socket.dev, socket.ino, socket.ctimeMs, props.model_path, props.build_info].join('|');
    let cached = session && sessions.get(session);
    if (cached?.identity !== identity) {
      cached = {identity, documents:new Map()};
      if (session) sessions.set(session, cached);
    }
    const needed = new Set(inputs.slice(1));
    for (const text of cached.documents.keys()) if (!needed.has(text)) cached.documents.delete(text);
    const missing = [inputs[0], ...[...needed].filter(text => !cached.documents.has(text))];
    let query;
    for (let start = 0; start < missing.length; start += 8) {
      const input = missing.slice(start, start + 8);
      const response = await jsonRequest(socketPath, '/v1/embeddings', {model:modelAlias, input}, stop);
      if (!Array.isArray(response.data) || response.data.length !== input.length)
        throw new Error('Embedding worker returned incomplete vectors.');
      const sorted = response.data.toSorted((a, b) => a.index - b.index);
      for (const [index, row] of sorted.entries()) {
        if (row.index !== index || !normalized(row.embedding)) throw new Error('Invalid embedding vector.');
        if (start === 0 && index === 0) query = row.embedding;
        else if (cached.documents.size < 96) cached.documents.set(input[index], row.embedding);
      }
    }
    return [query, ...inputs.slice(1).map(text => cached.documents.get(text))];
  };
}

function normalized(vector) {
  if (!Array.isArray(vector) || vector.length !== dimensions || !vector.every(Number.isFinite)) return;
  const norm = Math.hypot(...vector);
  if (Number.isFinite(norm) && norm > 0) return vector.map(value => value / norm);
}

export async function semanticCheckpointPassages(originals, question, embed, signal, session) {
  if (!embed || signal?.aborted || typeof question !== 'string' || !question.trim() || question.length > 2048)
    return [];
  // The exact selector owns explicit references and named revisions even when it abstains.
  if (/\bmsg:/i.test(question) || /[\p{L}\p{N}_./-]+\.[a-z][a-z0-9]{0,9}\b/iu.test(question)) return [];
  const passages = [];
  for (const source of originals) {
    for (const passage of passageWindows(source.text)) {
      // Only declare uniqueness after including every eligible public passage.
      if (passages.length === 96) return [];
      passages.push({...source, ...passage});
    }
  }
  if (passages.length < 2) return [];
  let vectors;
  try {
    const raw = await embed(['search_query: ' + question, ...passages.map(s => 'search_document: ' + s.text)], signal, session);
    if (!Array.isArray(raw) || raw.length !== passages.length + 1) return [];
    vectors = raw.map(normalized);
  } catch { return []; }
  if (signal?.aborted || vectors.some(v => !v)) return [];
  const [query, ...documents] = vectors;
  const ranked = documents.map((doc, i) => {
    let score = 0;
    for (let j = 0; j < dimensions; j++) score += query[j] * doc[j];
    return {passage:passages[i], score};
  }).sort((a, b) => b.score - a.score);
  const {passage, score} = ranked[0];
  const competitor = ranked.find(({passage:other}) => other.seq !== passage.seq ||
    other.start >= passage.start + passage.text.length || passage.start >= other.start + other.text.length);
  // No independent runner-up provides no measured ambiguity margin.
  return competitor && score >= 0.70 && score - competitor.score >= 0.06 ? [passage] : [];
}
