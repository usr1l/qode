// Numerical diagnostics only. Native sessions retain all content and lifecycle.
import {AsyncLocalStorage} from 'node:async_hooks';
import {randomUUID} from 'node:crypto';

const scopes = new AsyncLocalStorage();
const MAX = Number.MAX_SAFE_INTEGER;
export const payloadKey = Symbol.for('qode.diagnosticsPayload');
export const tokenFields = ['input_tokens', 'output_tokens', 'cached_input_tokens',
  'cache_write_tokens', 'reasoning_tokens', 'total_tokens'];
const numeric = value => typeof value === 'number' && Number.isFinite(value) && value >= 0 && value <= MAX;
const integer = value => Number.isSafeInteger(value) && value >= 0;
const nullableInteger = value => integer(value) ? value : null;
const increment = value => Math.min(MAX, value + 1);

export function diagnosticsPayload(payload, model) {
  const scope = scopes.getStore();
  if (!scope || model.provider !== 'qode-local') return undefined;
  if (model.id !== scope.model || payload.model !== scope.model)
    throw new Error('The loaded model changed before diagnostics request admission.');
  return {...payload, _qode_diagnostics: scope.identity};
}

export async function* scopedRequest(options, identity, next) {
  // Every iterator operation preserves its own scope; nested unclassified
  // requests mask their caller instead of inheriting a false session identity.
  const scope = identity ? {model: options.model, identity} : undefined;
  const stream = scopes.run(scope, () => next()[Symbol.asyncIterator]());
  let done = false;
  try {
    while (true) {
      const item = await scopes.run(scope, () => stream.next());
      if (item.done) { done = true; return; }
      yield item.value;
    }
  } finally {
    if (!done && stream.return) await scopes.run(scope, () => stream.return());
  }
}

class BusyTime {
  constructor(clock) { this.clock = clock; this.active = 0; this.started = 0; this.elapsed = 0; }
  start() { if (this.active++ === 0) this.started = this.clock(); }
  end() {
    if (!this.active) return;
    if (--this.active === 0) this.elapsed += Math.max(0, this.clock() - this.started);
  }
  value(now) { return Math.min(MAX, this.elapsed + (this.active ? Math.max(0, now - this.started) : 0)); }
}

export class NativeDiagnostics {
  constructor({clock = () => performance.now(), maxTools = 64} = {}) {
    this.clock = clock;
    this.started = clock(); this.ended = null;
    this.turnId = randomUUID();
    this.firstVisible = null; this.requests = 0;
    this.model = new BusyTime(clock); this.tools = new BusyTime(clock);
    this.approval = new BusyTime(clock); this.compaction = new BusyTime(clock);
    this.calls = new Set(); this.maxTools = maxTools;
    this.completed = 0; this.failed = 0; this.approvals = 0;
    this.compactions = 0; this.compactionFailures = 0;
    this.before = null; this.after = null; this.basis = 'unknown'; this.durable = false;
    this.droppedTools = 0; this.droppedContexts = 0;
    this.relay = null;
  }
  requestIdentity(sessionId, purpose) {
    return {version: 1, session_id: sessionId, turn_id: this.turnId,
      request_id: randomUUID(), purpose: purpose ?? 'agent'};
  }
  requestStart() { this.requests = increment(this.requests); this.model.start(); }
  requestEnd() { this.model.end(); }
  visible() { if (this.firstVisible === null) this.firstVisible = Math.max(0, this.clock() - this.started); }
  toolStart(id) {
    if (this.calls.has(id)) return;
    if (typeof id !== 'string' || id.length > 256 || this.calls.size >= this.maxTools) {
      this.droppedTools = increment(this.droppedTools); return;
    }
    this.calls.add(id); this.tools.start();
  }
  toolEnd(id, failed) {
    if (!this.calls.delete(id)) return;
    this.tools.end();
    if (failed) this.failed = increment(this.failed); else this.completed = increment(this.completed);
  }
  approvalStart() { this.approvals = increment(this.approvals); this.approval.start(); }
  approvalEnd() { this.approval.end(); }
  contextEvent(event) {
    if (!event || !['started', 'completed', 'failed', 'cancelled'].includes(event.phase)) {
      this.droppedContexts = increment(this.droppedContexts); return;
    }
    if (event.phase === 'started') { this.compactions = increment(this.compactions); this.compaction.start(); }
    else {
      this.compaction.end();
      if (event.phase === 'failed') this.compactionFailures = increment(this.compactionFailures);
    }
    this.before = nullableInteger(event.before_tokens);
    this.after = nullableInteger(event.after_tokens);
    this.basis = ['native-estimate', 'validated-tokenizer'].includes(event.measurement_basis) ? event.measurement_basis : 'unknown';
    this.durable = event.durable_progress === true;
  }
  finish() { if (this.ended === null) this.ended = this.clock(); }
  acceptRelay(value) {
    if (!value || !integer(value.model_requests) || !numeric(value.model_busy_ms)
        || !integer(value.dropped_requests) || !integer(value.dropped_tool_indexes)
        || !integer(value.tokens?.reported_requests)
        || tokenFields.some(key => value.tokens[key] !== null && !integer(value.tokens[key]))) return false;
    this.relay = {model_requests: value.model_requests, dropped_requests: value.dropped_requests,
      dropped_tool_indexes: value.dropped_tool_indexes,
      tokens: Object.fromEntries([...tokenFields, 'reported_requests'].map(key => [key, value.tokens[key]]))};
    return true;
  }
  snapshot() {
    const now = this.ended ?? this.clock(), relay = this.relay;
    const correlated = relay && relay.model_requests === this.requests;
    return {schema: 'qode.diagnostics', version: 1, clock: 'client-monotonic',
      duration_ms: Math.min(MAX, Math.max(0, now - this.started)),
      model_requests: Math.max(relay?.model_requests ?? 0, this.requests),
      model_busy_ms: this.model.value(now), first_visible_output_ms: this.firstVisible,
      tokens: relay ? {...relay.tokens} : {...Object.fromEntries(tokenFields.map(key => [key, null])), reported_requests: 0},
      tools: {completed: this.completed, failed: this.failed, active: this.tools.active, busy_ms: this.tools.value(now)},
      approvals: {count: this.approvals, active: this.approval.active, busy_ms: this.approval.value(now)},
      compaction: {count: this.compactions, failures: this.compactionFailures, active: this.compaction.active,
        busy_ms: this.compaction.value(now), before_tokens: this.before, after_tokens: this.after,
        measurement_basis: this.basis, durable_progress: this.durable},
      coverage: {relay: !relay ? 'unavailable' : relay.dropped_requests || !correlated ? 'partial' : 'available',
        tokens: 'provider-reported', correlation: correlated ? 'explicit-request-identity' : 'unavailable',
        timing: 'client-observed', backend_phases: 'unavailable'},
      dropped: {requests: relay?.dropped_requests ?? 0,
        tools: Math.min(MAX, this.droppedTools + (relay?.dropped_tool_indexes ?? 0)), contexts: this.droppedContexts}};
  }
}

export async function refreshRelay(diagnostics, endpoint, sessionId) {
  if (!endpoint) return;
  try {
    const url = new URL(endpoint.replace(/\/$/, '') + '/qode-diagnostics');
    if (url.protocol !== 'http:' || url.hostname !== '127.0.0.1' || url.username || url.password) return;
    url.searchParams.set('session_id', sessionId); url.searchParams.set('turn_id', diagnostics.turnId);
    const response = await fetch(url, {signal: AbortSignal.timeout(1000)});
    if (response.ok) {
      const text = await response.text();
      if (Buffer.byteLength(text) <= 16384) diagnostics.acceptRelay(JSON.parse(text));
    }
  } catch { /* Diagnostic transport failure never changes model/tool execution. */ }
}
