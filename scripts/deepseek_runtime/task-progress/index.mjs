// Observe native events. Progress and live text never execute tools or own history.
import {NativeDiagnostics, diagnosticsPayload, payloadKey, refreshRelay, scopedRequest} from './diagnostics.mjs';
import {ResearchActivity, researchAction} from './research.mjs';
export const inject = ['agents'];
const phases = {
  preparing: 'Preparing model request', waiting: 'Waiting for model output',
  reasoning: 'Model is reasoning', responding: 'Receiving response',
  tool_call: 'Preparing tool call', tools: 'Running tools', approval: 'Waiting for your approval',
  finishing: 'Finishing this step', completed: 'Turn complete', failed: 'Task failed', interrupted: 'Task interrupted',
  blocked: 'Task blocked', limited: 'Output token limit reached', stopped: 'Turn ended',
};
const clean = value => String(value ?? '').replace(/[\x00-\x1f\x7f-\x9f]/g, ' ').slice(0, 120);
const root = agent => agent.session.header.origin !== 'subagent' && agent.session.header.parentSession === undefined;

export function apply(ctx, config = {}) {
  const states = new WeakMap();
  const makeState = () => ({phase: '', label: '', step: 0, requests: 0, completed: 0, failed: 0,
    calls: new Map(), active: 0, approvals: 0, started: Date.now(), updated: Date.now(), sent: 0,
    diagnostics: new NativeDiagnostics(), research: new ResearchActivity()});
  const local = agent => (agent.session.requestHeader()?.config.provider ?? agent.options.provider) === 'qode-local';
  const emit = (agent, message) => {
    if (!config.terminalEvents || !root(agent) || agent.session.header.agentPreset !== undefined) return;
    // JSON text remains separate from the inherited approval socket.
    if (!process.stdout.destroyed) process.stdout.write(JSON.stringify({...message, sessionId: agent.session.id}) + '\n');
  };
  function snapshot(state) {
    return {phase: state.phase, label: state.label, step: state.step, requests: state.requests,
      tools_completed: state.completed, tools_failed: state.failed, active_tools: state.active,
      started_at: state.started, last_activity_at: state.updated,
      ...(state.turnId === undefined ? {} : {turn_id: state.turnId}),
      ...(state.research.action ? {action: state.research.action} : {}),
      checkpoints: [...state.research.checkpoints]};
  }
  const emitDiagnostics = (agent, state) => emit(agent, {type: 'qode_diagnostics', snapshot: state.diagnostics.snapshot()});
  function update(agent, phase, label, force = false) {
    const state = states.get(agent);
    if (!state) return;
    const changed = state.phase !== phase || state.label !== (label ?? phases[phase]);
    state.phase = phase; state.label = label ?? phases[phase]; state.updated = Date.now();
    if (force || changed || state.updated - state.sent >= 500) {
      state.sent = state.updated;
      emit(agent, {type: 'qode_progress', ...snapshot(state)});
      emitDiagnostics(agent, state);
    }
  }
  ctx.effect(() => {
    globalThis[payloadKey] = diagnosticsPayload;
    return () => { if (globalThis[payloadKey] === diagnosticsPayload) delete globalThis[payloadKey]; };
  });
  ctx.provide('qodeDiagnostics', {
    snapshot(agent) { return states.get(agent)?.diagnostics.snapshot() ?? null; },
    async refresh(agent) {
      const state = states.get(agent);
      if (!state) return null;
      await refreshRelay(state.diagnostics, config.endpoint, agent.session.id);
      return state.diagnostics.snapshot();
    },
    researchObservation(agent, observation) {
      const state = states.get(agent);
      if (!state || state.ended) return;
      state.research.repeated(observation);
      update(agent, state.phase, state.label, true);
    },
    contextEvent(agent, event) {
      if (!event) return;
      let state = states.get(agent);
      if (!state || event.phase === 'started' && state.ended) {
        state = makeState(); state.contextOnly = true; states.set(agent, state);
      }
      state.diagnostics.contextEvent(event);
      state.research.compacted(event);
      if (state.contextOnly && event.phase !== 'started') { state.ended = true; state.diagnostics.finish(); }
      update(agent, !state.contextOnly || event.phase === 'started' ? 'preparing' : event.phase === 'failed' ? 'failed'
        : event.phase === 'cancelled' ? 'interrupted' : 'completed',
        event.phase === 'started' ? 'Compacting context' : event.phase === 'failed' ? 'Context compaction failed'
          : event.phase === 'cancelled' ? 'Context compaction interrupted' : 'Context compaction complete', true);
    },
  });
  ctx.on('llm/stream', async function* (options, next) {
    const agent = options.provider === 'qode-local' && options.sessionId && ctx.agents.get(options.sessionId);
    const state = agent && states.get(agent);
    if (!state) { yield* scopedRequest(options, null, next); return; }
    const diagnostics = state.diagnostics;
    const identity = diagnostics.requestIdentity(agent.session.id, options.purpose);
    diagnostics.requestStart();
    try { yield* scopedRequest(options, identity, next); }
    finally {
      diagnostics.requestEnd();
      await refreshRelay(diagnostics, config.endpoint, agent.session.id);
      if (states.get(agent) === state) emitDiagnostics(agent, state);
    }
  });
  ctx.on('session/event', (session, event) => {
    const agent = ctx.agents.get(session.id);
    if (!agent || !local(agent)) return;
    if (event.type === 'turn/start') {
      const state = makeState();
      if (Number.isSafeInteger(event.time) && event.time >= 0) state.started = event.time;
      if (Number.isSafeInteger(event.data.turn) && event.data.turn >= 0) state.turnId = event.data.turn;
      states.set(agent, state);
      update(agent, 'preparing'); return;
    }
    const state = states.get(agent);
    if (!state) return;
    if (event.type === 'step/start') {
      state.step = event.data.step; update(agent, 'preparing', undefined, true);
    } else if (event.type === 'tool/call') {
      state.diagnostics.toolStart(event.data.callId);
      state.active++;
      const action = researchAction(event.data.name, event.data.arguments);
      state.research.start(action, state.active > 1);
      if (state.calls.size < 64) state.calls.set(event.data.callId, {name: clean(event.data.name), action});
      update(agent, 'tools', state.active > 1 ? `Running ${state.active} tools` : 'Using ' + clean(event.data.name), true);
    } else if (event.type === 'tool/result' && event.surfaceOp === 'append') {
      state.diagnostics.toolEnd(event.data.message.toolCallId, event.data.message.isError === true);
      const call = state.calls.get(event.data.message.toolCallId);
      const name = call?.name ?? 'tool';
      state.calls.delete(event.data.message.toolCallId);
      state.active = Math.max(0, state.active - 1);
      if (event.data.message.isError) state.failed++;
      else {
        state.completed++;
        if (event.data.message.content?.length) state.research.sourceOpened(call?.action);
      }
      update(agent, state.approvals ? 'approval' : 'tools', state.approvals ? undefined :
        state.active ? `Running ${state.active} tools` : name + (event.data.message.isError ? ' failed' : ' completed'), true);
    } else if (event.type === 'step/end') update(agent, 'finishing');
    else if (event.type === 'turn/end') {
      const reason = typeof event.data.reason === 'string' ? event.data.reason : event.data.reason?.kind;
      state.ended = true;
      state.research.action = '';
      state.diagnostics.finish();
      update(agent, {completed: 'completed', error: 'failed', aborted: 'interrupted', interrupted: 'interrupted',
        blocked: 'blocked', 'max-tokens': 'limited'}[reason] ?? 'stopped', undefined, true);
    }
  });
  ctx.on('agent/assistant-stream', ({agent, frame}) => {
    if (!local(agent)) return;
    const state = states.get(agent);
    if (!state) return;
    if (frame.type === 'start') {
      state.requests++;
      update(agent, 'waiting', undefined, true);
      emit(agent, {type: 'qode_stream', phase: 'start', attempt: frame.attemptId});
    } else if (frame.type === 'chunk') {
      const chunk = frame.chunk;
      if (chunk.type === 'text-delta' && chunk.text) {
        state.diagnostics.visible();
        update(agent, 'responding');
        // Bound each display frame and keep Unicode code points intact.
        let part = '';
        for (const character of chunk.text) {
          part += character;
          if (part.length >= 2048) { emit(agent, {type: 'qode_stream', phase: 'delta', attempt: frame.attemptId, text: part}); part = ''; }
        }
        if (part) emit(agent, {type: 'qode_stream', phase: 'delta', attempt: frame.attemptId, text: part});
      } else if (chunk.type === 'reasoning-delta' && chunk.text) update(agent, 'reasoning');
      else if (chunk.type === 'tool-call-delta') update(agent, 'tool_call');
    } else if (frame.type === 'end') {
      const committed = frame.outcome.kind === 'committed' && frame.outcome.eventType === 'assistant/message';
      const event = committed ? agent.session.eventAt(frame.outcome.seq) : undefined;
      emit(agent, {type: 'qode_stream', phase: 'end', attempt: frame.attemptId,
        committed, interrupted: event?.data.interrupted === true});
    }
  });
  ctx.on('approval/request', async (request, next) => {
    const state = states.get(request.agent);
    if (!state) return next();
    state.diagnostics.approvalStart();
    state.approvals++; update(request.agent, 'approval', undefined, true);
    try { return await next(); }
    finally {
      state.diagnostics.approvalEnd();
      state.approvals--;
      if (!state.ended) update(request.agent, state.approvals ? 'approval' : 'tools', undefined, true);
    }
  }, {prepend: true});
  if (config.web) ctx.inject(['connection'], web => {
    web.effect(() => web.connection.fetch.register({path: '/api/qode/task-progress', methods: ['GET'], requestBody: 'buffered',
      fetch(request) {
        const id = new URL(request.url).searchParams.get('session_id');
        if (!id || !/^[A-Za-z0-9_-]{1,250}$/.test(id)) return Response.json({error: 'Choose a native conversation.'}, {status: 400});
        const agent = ctx.agents.get(id), state = agent && states.get(agent);
        return Response.json(state ? snapshot(state) : {phase: 'idle'}, {headers: {'Cache-Control': 'no-store'}});
      }}));
    web.effect(() => web.connection.fetch.register({path: '/api/qode/diagnostics', methods: ['GET'], requestBody: 'buffered',
      async fetch(request) {
        const id = new URL(request.url).searchParams.get('session_id');
        if (!id || !/^[A-Za-z0-9_-]{1,250}$/.test(id)) return Response.json({error: 'Choose a native conversation.'}, {status: 400});
        const agent = ctx.agents.get(id), state = agent && states.get(agent);
        if (!state) return Response.json({error: 'No diagnostics collected in this process for this conversation.'}, {status: 404,
          headers: {'Cache-Control': 'no-store'}});
        await refreshRelay(state.diagnostics, config.endpoint, id);
        return Response.json(state.diagnostics.snapshot(), {headers: {'Cache-Control': 'no-store'}});
      }}));
  });
}
