// Native Connection owns authentication. Python owns validated atomic settings.
import {spawn} from 'node:child_process';
import {createRequire} from 'node:module';
import {pathToFileURL} from 'node:url';
import {initializeCompactionChannel, sourceStorage} from './compaction.mjs';
import {recordTaskBoundary} from './checkpoint-boundaries.mjs';
import {addCheckpointRecall, hasCheckpoint} from './checkpoint-retrieval.mjs';
import {checkpointSemanticClient} from './checkpoint-semantic.mjs';
import {compactionView, createContextGuard, effectiveSettings} from './context.mjs';
import {reasoningPayload, reasoningPayloadKey} from './reasoning.mjs';
import {contextSnapshot, directChat, observeContextOperation, usesDistillCheckpoints} from './lifecycle.mjs';
import {assertIdleBoundary} from '../idle-boundary.mjs';

export const inject = ['qodeSharedModel', 'llm', 'agents', 'sessions', 'tokenMeter', 'commands'];
const validId = value => typeof value === 'string' && /^[A-Za-z0-9_-]{1,250}$/.test(value);

export function bridgeClient(config) {
  const children = new Set();
  let closed = false;
  function call(input, signal) {
    if (closed) throw new Error('Chat settings are closed.');
    if (children.size >= 8) throw new Error('Chat settings are busy. Try again shortly.');
    return new Promise((resolve, reject) => {
      const child = spawn(config.python, [config.helper, config.path, config.stateDir], {
        stdio: ['pipe', 'pipe', 'pipe'],
        env: Object.fromEntries(['PATH', 'HOME', 'LANG'].filter(key => process.env[key] !== undefined)
          .map(key => [key, process.env[key]])),
      });
      children.add(child);
      const chunks = [];
      let bytes = 0, failed;
      const stop = () => {
        failed = new Error('Chat settings operation interrupted; reopen settings to check saved values.');
        child.kill('SIGTERM');
      };
      const timer = setTimeout(stop, 10000);
      signal?.addEventListener('abort', stop, {once: true});
      if (signal?.aborted) stop();
      child.stdout.on('data', chunk => {
        bytes += chunk.length;
        if (bytes > 65536) { failed = new Error('Chat settings response too large.'); child.kill('SIGTERM'); }
        else chunks.push(chunk);
      });
      child.stderr.resume();
      child.stdin.on('error', () => {});
      child.on('error', error => { failed = error; });
      child.on('close', code => {
        clearTimeout(timer); signal?.removeEventListener('abort', stop); children.delete(child);
        if (failed) return reject(failed);
        try {
          const response = JSON.parse(Buffer.concat(chunks).toString('utf8'));
          if (response.error) throw new Error(response.error);
          if (code !== 0 || !response.result) throw new Error('Chat settings helper failed.');
          resolve(response.result);
        } catch (error) { reject(error); }
      });
      child.stdin.end(JSON.stringify(input));
    });
  }
  async function close() {
    closed = true;
    await Promise.all([...children].map(child => new Promise(resolve => {
      child.once('close', resolve); child.kill('SIGTERM');
    })));
  }
  return {call, close};
}

export async function apply(ctx, config) {
  const require = createRequire(config.runtimePackage ?? process.env.QODE_DSH_PACKAGE);
  initializeCompactionChannel();
  const {saveTextFile, sessionDir} = await import(pathToFileURL(require.resolve('@deepseek-ai/dsh-spill-local')));
  const maintenance = sourceStorage(process.env.DSH_HOME, saveTextFile, sessionDir);
  const {BasicCompactionEngine} = await import(pathToFileURL(require.resolve('@deepseek-ai/dsh-compaction-basic')));
  const {createUserMessage, isAgentLoopRequest} = await import(pathToFileURL(require.resolve('@deepseek-ai/dsh-llm')));
  const {appendPluginRecord} = await import(pathToFileURL(require.resolve('@deepseek-ai/dsh-session')));
  ctx.on('session/event', (session, event) => {
    if (event.type !== 'user/message' && event.type !== 'assistant/message') return;
    const agent = ctx.agents.get(session.id);
    if (!agent || (agent.options.provider ?? session.requestHeader()?.config.provider) !== 'qode-local'
        || !usesDistillCheckpoints(ctx.qodeSharedModel.current().model)
        || !directChat(ctx, agent, session.requestHeader()?.tools ?? [])) return;
    recordTaskBoundary(session, event, appendPluginRecord);
  });
  const embed = checkpointSemanticClient(process.env.QODE_CHECKPOINT_EMBED_SOCKET);
  const bridge = bridgeClient(config);
  ctx.effect(() => {
    globalThis[reasoningPayloadKey] = reasoningPayload;
    return () => {
      if (globalThis[reasoningPayloadKey] === reasoningPayload) delete globalThis[reasoningPayloadKey];
    };
  });
  const snapshots = new WeakMap();
  const latestCompaction = new WeakMap();
  const turnPreferences = new WeakMap();
  const initialization = new Map();
  let initialAssigned = false;
  const initialize = (session, signal) => {
    if (!initialization.has(session.id)) {
      const established = session.requestHeader() !== undefined;
      const useInitial = !initialAssigned && config.initialSettings !== undefined
        && session.header.origin !== 'subagent' && session.header.parentSession === undefined
        && !established;
      if (useInitial) initialAssigned = true;
      const pending = (async () => {
        const current = await ctx.qodeSharedModel.refresh();
        return bridge.call({action: 'initialize', session_id: session.id,
          defaults: useInitial ? config.initialSettings : config.defaults,
          preserve_reasoning_default: established,
          ...!useInitial && current.model?.key ? {model_key: current.model.key} : {}}, signal);
      })();
      initialization.set(session.id, pending);
      pending.catch(() => initialization.delete(session.id));
    }
    return initialization.get(session.id);
  };
  const engineOf = agent => {
    // Native web presets own isolated compaction instances; agent.ctx alone
    // does not expose services inside the retained preset's isolated group.
    const engine = ctx.get('agentPresets')?.serviceFor(agent, 'compaction') ?? ctx.get('compaction');
    if (!(engine instanceof BasicCompactionEngine)) throw new Error('Native basic compaction is required for Chat context limits.');
    return engine;
  };
  const chatSettings = (agent, saved, model) =>
    effectiveSettings(saved, config.overrides ?? {}, model, directChat(ctx, agent));
  const observe = (agent, trigger, view, signal, operation) => observeContextOperation({
    agent, trigger, signal, operation, measure: () => view.ctx.tokenMeter.measure(agent.session),
    notify: event => ctx.get('qodeDiagnostics')?.contextEvent(agent, event),
    remember: event => latestCompaction.set(agent, event),
  });
  const guard = createContextGuard({getAgent: id => ctx.agents.get(id),
    getSnapshot: agent => snapshots.get(agent), getEngine: engineOf,
    compact: BasicCompactionEngine.prototype.compactIfNeeded, isAgentRequest: isAgentLoopRequest, observe, maintenance});
  const preferences = (agent, signal) => {
    if (!turnPreferences.has(agent)) {
      const pending = initialize(agent.session, signal).then(() =>
        bridge.call({action: 'read', session_id: agent.session.id}, signal)).then(record => record.settings);
      turnPreferences.set(agent, pending);
      pending.catch(() => turnPreferences.delete(agent));
    }
    return turnPreferences.get(agent);
  };
  ctx.provide('qodeThreadSettings', {
    preferences,
    async inspectPreferences(agent, signal) {
      signal?.throwIfAborted();
      await initialize(agent.session, signal);
      return (await bridge.call({action: 'read', session_id: agent.session.id}, signal)).settings;
    },
    async context(agent, signal) {
      signal?.throwIfAborted();
      await initialize(agent.session, signal);
      const record = await bridge.call({action: 'read', session_id: agent.session.id}, signal);
      const current = await ctx.qodeSharedModel.refresh();
      const settings = chatSettings(agent, record.settings, current.model);
      return contextSnapshot(ctx.tokenMeter.measure(agent.session), settings, latestCompaction.get(agent));
    },
    async compactNow(engine, agent, signal, sourceCommandId) {
      signal?.throwIfAborted();
      await initialize(agent.session, signal);
      const record = await bridge.call({action: 'read', session_id: agent.session.id}, signal);
      const current = await ctx.qodeSharedModel.refresh();
      const settings = chatSettings(agent, record.settings, current.model);
      const view = compactionView(engine, settings, {provider: 'qode-local', model: current.model.id}, maintenance);
      Object.defineProperty(view, 'qodeThreadScoped', {value: true, configurable: true});
      return observe(agent, 'manual', view, signal,
        () => view.runCompaction(() => BasicCompactionEngine.prototype.compactNow.call(view, agent, signal, sourceCommandId), signal));
    },
  });
  const {CommandDefinitionId} = await import(pathToFileURL(require.resolve('@deepseek-ai/dsh-commands/brand')));
  ctx.commands.register({definitionId: CommandDefinitionId('@qode/context'), name: 'context',
    description: 'Inspect this conversation context estimate and compaction policy',
    async handler(invocation) {
      if (invocation.rawInput.trim()) return {kind: 'error', text: 'Usage: /context (no arguments)'};
      assertIdleBoundary(invocation.agent);
      const snapshot = await ctx.qodeThreadSettings.context(invocation.agent, invocation.signal);
      return {kind: 'success', text: JSON.stringify(snapshot)};
    }});
  ctx.on('session/created', session => { void initialize(session).catch(error => ctx.logger.warn(String(error.message))); });
  ctx.on('session/disposed', session => initialization.delete(session.id));
  ctx.on('agent/request', async ({agent, turn, signal}, next) => {
    const request = await next();
    if (request.provider !== 'qode-local') return request;
    const current = await ctx.qodeSharedModel.refresh();
    if (!current.model) throw new Error(current.message || 'Load one model first.');
    let snapshot = snapshots.get(agent);
    if (!snapshot || snapshot.turn !== turn) {
      const saved = await preferences(agent, signal);
      const settings = chatSettings(agent, saved, current.model);
      snapshot = {turn, settings, route: {provider: 'qode-local', model: current.model.id}};
      snapshots.set(agent, snapshot);
      guard.clear(agent);
    }
    if (snapshot.route.model !== current.model.id
        || snapshot.settings.loaded_context_tokens !== current.model.contextWindow)
      throw new Error('The loaded model changed during this turn. Resume after the model operation finishes.');
    // A native request header can retain an explicit choice across resumed turns.
    // Clearing it allows the provider default to apply again.
    const {reasoningEffort: _previousReasoning, ...base} = request;
    const {native_reasoning_effort, max_output_tokens, temperature} = snapshot.settings;
    return {...base, model: current.model.id, maxTokens: max_output_tokens, temperature,
      ...(native_reasoning_effort === undefined ? {} : {reasoningEffort: native_reasoning_effort})};
  }, {prepend: true});
  ctx.on('agent/pre-step', async ({agent, signal}, next) => {
    const decision = await next();
    const provider = agent.session.requestHeader()?.config.provider ?? agent.options.provider;
    if (decision.kind !== 'enter' || provider !== 'qode-local'
        || !decision.messages.some(message => message.source.kind === 'user') || !hasCheckpoint(agent.session))
      return decision;
    if (!directChat(ctx, agent)) return decision;
    const {model} = await ctx.qodeSharedModel.refresh();
    if (!usesDistillCheckpoints(model)) return decision;
    const settings = chatSettings(agent, await preferences(agent, signal), model);
    const messages = await addCheckpointRecall(agent.session, decision.messages, ctx.tokenMeter, settings,
      createUserMessage, embed, signal);
    return messages === decision.messages ? decision : {...decision, messages};
  }, {prepend: true});
  ctx.on('llm/stream', guard.stream, {prepend: true});
  ctx.on('agent/request-error', guard.requestError, {prepend: true});
  ctx.on('agent/status', ({agent, status}) => {
    if (status === 'idle') { guard.clear(agent); turnPreferences.delete(agent); }
  });

  if (config.web) ctx.inject(['connection', 'sessionController'], web => {
    const response = (data, status = 200) => Response.json(data, {status, headers: {'Cache-Control': 'no-store'}});
    web.effect(() => web.connection.fetch.register({path: '/api/qode/thread-settings', methods: ['GET', 'POST'], requestBody: 'buffered',
      async fetch(request) {
        try {
          let input;
          if (request.method === 'GET') input = {action: 'read', session_id: new URL(request.url).searchParams.get('session_id')};
          else {
            if (!request.headers.get('content-type')?.startsWith('application/json')) return response({error: 'Send JSON Chat settings.'}, 415);
            const body = await request.text();
            if (Buffer.byteLength(body) > 8192) return response({error: 'Request too large.'}, 413);
            input = JSON.parse(body);
          }
          if (!validId(input?.session_id) || !['read', 'save'].includes(input.action)) throw new Error('Choose a native conversation.');
          // Read-only inspection checks persisted identities without resuming or
          // stealing the native history writer from another interface.
          const inspected = await web.sessionController.inspect(input.session_id, request.signal);
          if (inspected.meta.origin === 'subagent' || inspected.meta.parentSession !== undefined)
            throw new Error('Change settings on an ordinary conversation.');
          const current = await ctx.qodeSharedModel.refresh();
          const reasoning = current.model?.reasoning ?? {};
          let result;
          if (input.action === 'save') result = await bridge.call({action: 'save', session_id: input.session_id,
            settings: input.settings, revision: input.revision, reasoning}, request.signal);
          else result = await bridge.call({action: 'initialize', session_id: input.session_id, defaults: config.defaults,
            reasoning, preserve_reasoning_default: inspected.events.some(event => event.type === 'request/header'),
            ...current.model?.key ? {model_key: current.model.key} : {}}, request.signal);
          const capacity = current.model?.contextWindow ?? null;
          return response({...result, loaded_context_tokens: capacity,
            loaded_model_id: current.model?.id ?? null,
            execution_overrides: config.overrides ?? {},
            effective_context_tokens: capacity === null ? null
              : Math.min(config.overrides?.context_tokens ?? result.settings.context_tokens, capacity)});
        } catch (error) { return response({error: String(error.message || error)}, 400); }
      },
    }));
  });
  ctx.on('dispose', () => bridge.close());
}
