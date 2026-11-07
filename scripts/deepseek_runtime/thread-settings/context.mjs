// Keep policy per request. Native DeepSeek owns every surface replacement.
export const COMPACTED = 'QODE_CONTEXT_COMPACTED';
export const EXCEEDED = 'QODE_CONTEXT_LIMIT';

export function effectiveSettings(saved, overrides, model) {
  const settings = {...saved, ...overrides};
  for (const key of ['context_tokens', 'max_output_tokens'])
    if (!Number.isSafeInteger(settings[key]) || settings[key] <= 0)
      throw new Error('Invalid chat ' + key + '. Reopen Chat settings.');
  if (typeof settings.temperature !== 'number' || !Number.isFinite(settings.temperature)
      || settings.temperature < 0 || settings.temperature > 2)
    throw new Error('Invalid chat temperature. Reopen Chat settings.');
  if (!model || !Number.isSafeInteger(model.contextWindow) || model.contextWindow <= 0)
    throw new Error('Load one model before sending a message.');
  const context = Math.min(settings.context_tokens, model.contextWindow);
  if (settings.max_output_tokens >= context)
    throw new Error('Chat output limit must be below the loaded model context. Change Chat settings.');
  return {...settings, effective_context_tokens: context, loaded_context_tokens: model.contextWindow};
}

export function compactionView(engine, settings, route) {
  const view = Object.create(engine);
  const source = engine.ctx;
  const llm = Object.create(source.llm);
  llm.resolveModelInfo = async (...args) => {
    const info = await source.llm.resolveModelInfo(route.provider, route.model, args[2]);
    return {...info, context: {...info.context, contextWindow: settings.effective_context_tokens}};
  };
  const meter = Object.create(source.tokenMeter);
  meter.measure = (session, header) => source.tokenMeter.measure(session, header ?? {
    ...session.requestHeader(), config: {...session.requestHeader()?.config, ...route,
      maxTokens: settings.max_output_tokens, temperature: settings.temperature},
  });
  const messageBudget = settings.effective_context_tokens - settings.max_output_tokens;
  const headroom = Math.min(1024, Math.floor(messageBudget / 8));
  // Service views are also the native Cordis extension convention. Never mutate
  // the shared service, provider metadata, agent identity, or native Session.
  Object.defineProperties(view, {
    ctx: {configurable: true, writable: true, value: {
      llm, tokenMeter: meter, sessions: source.sessions, logger: source.logger,
      get: source.get.bind(source), waterfall: source.waterfall.bind(source),
    }},
    config: {configurable: true, writable: true, value: {
      ...engine.config, modelPolicies: [], headroomTokens: headroom,
      retainTokens: Math.floor(messageBudget * .16), retainRatio: undefined,
      maxTokens: Math.min(settings.max_output_tokens, 2048, Math.max(1, Math.floor(messageBudget / 4))),
      summarizationProvider: route.provider, summarizationModel: route.model,
      compactionRetries: 1,
    }},
  });
  return view;
}

export function failure(code, message) {
  return {type: 'finish', reason: {kind: 'error', failure: {code, message}}};
}

export function createContextGuard({getAgent, getSnapshot, getEngine, compact, isAgentRequest, countPayload, payloadHookReady = () => true, warn = () => {}}) {
  const retries = new WeakMap();
  const grants = new WeakMap();
  const MAX_REBUILDS = 2;
  function clear(agent) { retries.delete(agent); grants.delete(agent); }
  async function reduce(agent, settings, options, signal, trigger, exactTokens) {
    signal?.throwIfAborted();
    const engine = getEngine(agent);
    const view = compactionView(engine, settings, options);
    const generation = agent.session.surface.replaceGeneration;
    if (exactTokens !== undefined) {
      const meter = view.ctx.tokenMeter;
      const nativeMeasure = meter.measure;
      // Native selection retains a balanced recent tail and can summarize
      // earlier completed tool steps in the same turn. Retaining the entire
      // current turn here would eventually prevent any useful compaction.
      const budget = settings.effective_context_tokens - settings.max_output_tokens;
      view.config.headroomTokens = Math.max(view.config.headroomTokens,
        Math.ceil(budget - settings.effective_context_tokens * .8));
      view.config.compactionRetries = 0;
      meter.measure = (session, header) => {
        const measured = nativeMeasure(session, header);
        return session.surface.replaceGeneration === generation
          ? {...measured, totalTokens: exactTokens} : measured;
      };
    }
    try { await compact.call(view, agent, trigger, signal); }
    catch (error) {
      if (signal?.aborted || agent.session.surface.replaceGeneration <= generation) throw error;
      // The native transaction can commit useful progress before a later
      // convergence check fails. Rebuild from that durable progress once.
    }
    signal?.throwIfAborted();
    if (agent.session.surface.replaceGeneration <= generation) return false;
    return true;
  }
  async function* estimatedStream(options, next) {
    if (options.provider !== 'qode-local' || !isAgentRequest(options) || options.purpose !== undefined) {
      yield* next(); return;
    }
    const agent = getAgent(options.sessionId);
    const snapshot = agent && getSnapshot(agent);
    if (!agent || !snapshot) throw new Error('Chat settings were not resolved before model dispatch.');
    const settings = snapshot.settings;
    const engine = getEngine(agent);
    const messageBudget = settings.effective_context_tokens - settings.max_output_tokens;
    const measure = () => engine.ctx.tokenMeter.measure(agent.session).totalTokens;
    const measurement = engine.ctx.tokenMeter.measure(agent.session);
    const before = measurement.totalTokens;
    const nodes = measurement.nodes ?? [];
    let newestUser = 0, system = 0;
    for (const node of nodes) {
      const event = agent.session.eventAt(node.seq);
      if (event?.type === 'system/message') system += node.tokens;
      if (event?.type === 'user/message' && event.data.source.kind === 'user') newestUser = node.tokens;
    }
    const envelope = Number.isFinite(measurement.surfaceTokens)
      ? Math.max(0, before - measurement.surfaceTokens) : 0;
    if (newestUser + system + envelope > messageBudget) {
      yield failure(EXCEEDED, 'The newest message, system instructions and tools exceed this chat\'s '
        + settings.effective_context_tokens.toLocaleString('en-US')
        + '-token budget. Shorten the message or increase Chat context. No model request was sent.');
      return;
    }
    // Trigger ahead of the cap, leaving room for the next tool result. A large
    // newest message remains verbatim in native compaction's retained tail.
    const threshold = Math.min(settings.effective_context_tokens * .8,
      messageBudget - Math.min(1024, Math.floor(messageBudget / 8)));
    let currentTokens = before;
    if (before >= threshold && (retries.get(agent) ?? 0) < MAX_REBUILDS) {
      let changed;
      try { changed = await reduce(agent, settings, options, options.signal, 'pressure'); }
      catch (error) {
        if (options.signal?.aborted) throw error;
        yield failure(EXCEEDED, 'Chat context could not be compacted: ' + String(error.message || error));
        return;
      }
      if (changed) {
        retries.set(agent, (retries.get(agent) ?? 0) + 1);
        grants.set(agent, agent.session.surface.replaceGeneration);
        yield failure(COMPACTED, 'Chat history compacted; rebuilding the native request.');
        return;
      }
      // An awaited compaction attempt can admit new session events even when
      // it leaves the history unchanged. Reprice after that asynchronous gap.
      currentTokens = measure();
    }
    if (currentTokens > messageBudget) {
      yield failure(EXCEEDED, 'This message and retained context exceed this chat\'s '
        + settings.effective_context_tokens.toLocaleString('en-US')
        + '-token budget. Shorten the message or increase Chat context. No model request was sent.');
      return;
    }
    let succeeded = false;
    for await (const chunk of next()) {
      if (chunk.type === 'finish' && !['error', 'aborted'].includes(chunk.reason.kind)) succeeded = true;
      yield chunk;
    }
    if (succeeded) clear(agent);
  }
  function eligible(options) {
    return options.provider === 'qode-local' && isAgentRequest(options) && options.purpose === undefined;
  }
  async function* stream(options, next) {
    if (!countPayload || !eligible(options) || !payloadHookReady()) {
      if (countPayload && eligible(options) && !payloadHookReady())
        warn('Exact token admission unavailable: PAYLOAD_HOOK_UNAVAILABLE; using native estimation.');
      yield* estimatedStream(options, next); return;
    }
    // The awaited adapter hook receives the final serialization, including tools.
    // Admission here would still rely on the inaccurate pre-serialization meter.
    let succeeded = false;
    for await (const chunk of next()) {
      if (chunk.type === 'finish' && !['error', 'aborted'].includes(chunk.reason.kind)) succeeded = true;
      yield chunk;
    }
    if (succeeded) clear(getAgent(options.sessionId));
  }
  async function admitPayload(options, wire) {
    const summary = options.provider === 'qode-local' && options.purpose === 'compaction';
    if (!countPayload || (!eligible(options) && !summary)) return;
    options.signal?.throwIfAborted();
    const agent = getAgent(options.sessionId);
    const snapshot = agent && getSnapshot(agent);
    if (summary && !snapshot) {
      warn('Exact summary admission unavailable: NO_CHAT_SNAPSHOT; using native estimation.');
      return;
    }
    if (!snapshot || snapshot.route.model !== wire.model || snapshot.route.model !== options.model)
      throw Error('Chat settings or loaded model changed before token counting.');
    const settings = snapshot.settings;
    // A summary has its own native output allowance. Its caller already owns
    // history replacement; never invoke compaction recursively from this hook.
    const outputCap = summary ? options.maxTokens : settings.max_output_tokens;
    if (summary && (!Number.isSafeInteger(outputCap) || outputCap <= 0
        || outputCap > settings.max_output_tokens)) {
      warn('Exact summary admission unavailable: OUTPUT_CAP_CHANGED; using native estimation.');
      return;
    }
    const clamped = wire.max_tokens !== outputCap;
    // Pi may reduce the requested cap using its character estimate and reserve.
    // Restore only a reduced, otherwise unchanged per-chat request after counting
    // proves that its complete input and configured output fit. Unknown option
    // changes and unsupported projections retain the original provider cap.
    const restorable = clamped && options.maxTokens === outputCap
      && Number.isSafeInteger(wire.max_tokens) && wire.max_tokens > 0
      && wire.max_tokens < outputCap;
    if (clamped && !restorable)
      warn('Exact token admission unavailable: OUTPUT_CAP_CHANGED; using native estimation.');
    const candidate = restorable ? {...wire, max_tokens: outputCap} : wire;
    const counted = clamped && !restorable ? null : await countPayload(candidate, options.signal);
    options.signal?.throwIfAborted();
    if (getSnapshot(agent) !== snapshot)
      throw Error('Chat settings changed during token counting.');
    if (counted === null) {
      // Explicit unsupported/error fallback retains the original native policy.
      for await (const chunk of estimatedStream(options, async function* () {}))
        if (chunk.type === 'finish' && chunk.reason.kind === 'error') return chunk.reason.failure;
      return;
    }
    if (counted.model !== snapshot.route.model || counted.context_tokens !== settings.loaded_context_tokens)
      throw Error('Loaded model capacity changed during token counting.');
    const budget = settings.effective_context_tokens - outputCap;
    const threshold = Math.min(settings.effective_context_tokens * .8,
      budget - Math.min(1024, Math.floor(budget / 8)));
    if (!summary && counted.input_tokens >= threshold && (retries.get(agent) ?? 0) < MAX_REBUILDS) {
      try {
        // Keep native balanced-tail selection. Recount only the rebuilt request
        // after one durable replacement, never a stale payload.
        if (await reduce(agent, settings, options, options.signal, 'pressure', counted.input_tokens)) {
          retries.set(agent, (retries.get(agent) ?? 0) + 1);
          grants.set(agent, agent.session.surface.replaceGeneration);
          return {code: COMPACTED, message: 'Chat history compacted; rebuilding the native request.'};
        }
      } catch (error) {
        if (options.signal?.aborted) throw error;
        return {code: EXCEEDED, message: 'Chat context could not be compacted. No model request was sent.'};
      }
    }
    if (counted.input_tokens > budget) return {code: EXCEEDED,
      message: 'The serialized request exceeds this chat context budget. Shorten the message or increase Chat context. No model request was sent.'};
    options.signal?.throwIfAborted();
    if (restorable) wire.max_tokens = outputCap;
  }
  async function requestError({agent, provider, failure: error, signal}, next) {
    if (provider !== undefined && provider !== 'qode-local') return next();
    if (signal?.aborted) return next();
    if (error.code === COMPACTED && grants.get(agent) === agent.session.surface.replaceGeneration) {
      grants.delete(agent);
      return {kind: 'retry'};
    }
    // Keep native provider-confirmed overflow recovery, with the same bounded
    // native history replacement and no retry without durable progress.
    if (error.code === 'CONTEXT_WINDOW_EXCEEDED' && (retries.get(agent) ?? 0) < MAX_REBUILDS) {
      const snapshot = getSnapshot(agent);
      try {
        if (snapshot && await reduce(agent, snapshot.settings, snapshot.route, signal, 'context-overflow')) {
          retries.set(agent, (retries.get(agent) ?? 0) + 1);
          return {kind: 'retry'};
        }
      } catch (error) { if (signal?.aborted) throw error; }
    }
    return next();
  }
  return {stream, requestError, clear, admitPayload};
}
