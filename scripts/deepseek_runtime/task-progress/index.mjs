// Observe native events. Progress and live text never execute tools or own history.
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
  const local = agent => (agent.session.requestHeader()?.config.provider ?? agent.options.provider) === 'qode-local';
  const emit = (agent, message) => {
    if (!config.terminalEvents || !root(agent) || agent.session.header.agentPreset !== undefined) return;
    // JSON text remains separate from the inherited approval socket.
    if (!process.stdout.destroyed) process.stdout.write(JSON.stringify({...message, sessionId: agent.session.id}) + '\n');
  };
  function snapshot(state) {
    return {phase: state.phase, label: state.label, step: state.step, requests: state.requests,
      tools_completed: state.completed, tools_failed: state.failed, active_tools: state.active,
      started_at: state.started, last_activity_at: state.updated};
  }
  function update(agent, phase, label, force = false) {
    const state = states.get(agent);
    if (!state) return;
    const changed = state.phase !== phase || state.label !== (label ?? phases[phase]);
    state.phase = phase; state.label = label ?? phases[phase]; state.updated = Date.now();
    if (force || changed || state.updated - state.sent >= 500) {
      state.sent = state.updated;
      emit(agent, {type: 'qode_progress', ...snapshot(state)});
    }
  }
  ctx.on('session/event', (session, event) => {
    const agent = ctx.agents.get(session.id);
    if (!agent || !local(agent)) return;
    if (event.type === 'turn/start') {
      states.set(agent, {phase: '', label: '', step: 0, requests: 0, completed: 0, failed: 0,
        calls: new Map(), active: 0, approvals: 0, started: Date.now(), updated: Date.now(), sent: 0});
      update(agent, 'preparing'); return;
    }
    const state = states.get(agent);
    if (!state) return;
    if (event.type === 'step/start') {
      state.step = event.data.step; update(agent, 'preparing', undefined, true);
    } else if (event.type === 'tool/call') {
      state.active++;
      if (state.calls.size < 64) state.calls.set(event.data.callId, clean(event.data.name));
      update(agent, 'tools', state.active > 1 ? `Running ${state.active} tools` : 'Using ' + clean(event.data.name), true);
    } else if (event.type === 'tool/result' && event.surfaceOp === 'append') {
      const name = state.calls.get(event.data.message.toolCallId) ?? 'tool';
      state.calls.delete(event.data.message.toolCallId);
      state.active = Math.max(0, state.active - 1);
      if (event.data.message.isError) state.failed++; else state.completed++;
      update(agent, state.approvals ? 'approval' : 'tools', state.approvals ? undefined :
        state.active ? `Running ${state.active} tools` : name + (event.data.message.isError ? ' failed' : ' completed'), true);
    } else if (event.type === 'step/end') update(agent, 'finishing');
    else if (event.type === 'turn/end') {
      const reason = typeof event.data.reason === 'string' ? event.data.reason : event.data.reason?.kind;
      state.ended = true;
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
    state.approvals++; update(request.agent, 'approval', undefined, true);
    try { return await next(); }
    finally {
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
  });
}
