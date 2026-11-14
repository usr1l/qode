// Terminal presentation of native DeepSeek permissions. No Qode permission policy.
import {TerminalControlChannel} from './channel.mjs';
import {assertIdleBoundary} from '../idle-boundary.mjs';

export const name = 'qode-terminal-control';
export const inject = ['permissionPresets', 'approval', 'sandboxPolicy', 'sessions',
  'agents', 'agentLoop', 'agentDefaultModel', 'sessionQuery', 'sessionPersistence', 'commands', 'fs'];

const validId = value => typeof value === 'string' && /^[A-Za-z0-9_-]{1,256}$/.test(value);
const rootSession = session => session.header.origin !== 'subagent' && session.header.parentSession === undefined
  && session.header.agentPreset === undefined;

function configuration(config) {
  const operation = config.operation ?? 'turn';
  if (!['turn', 'inspect', 'set', 'context', 'compact', 'tools', 'tools-reset', 'skill-check', 'skill-list'].includes(operation))
    throw new Error('Unknown terminal control operation.');
  if (config.sessionId !== undefined && !validId(config.sessionId)) throw new Error('Invalid terminal session identity.');
  if (operation === 'set' && (!config.sessionId || typeof config.preset !== 'string'))
    throw new Error('Changing saved permissions requires a session and native preset.');
  if (['context', 'compact', 'tools', 'tools-reset', 'skill-check', 'skill-list'].includes(operation) && !config.sessionId)
    throw new Error('This native command requires an existing conversation.');
  if (operation === 'skill-check' && (typeof config.skillName !== 'string' || !config.skillName
      || config.skillName.length > 256)) throw new Error('Choose a skill name.');
  if (config.initialPreset !== undefined && (operation !== 'turn' || config.sessionId !== undefined
      || typeof config.initialPreset !== 'string'))
    throw new Error('An initial permission preset belongs only to a new conversation.');
  return {...config, operation};
}

export function permissionState(ctx, session) {
  const catalog = ctx.permissionPresets.catalog();
  const current = session ? ctx.permissionPresets.current(session) : catalog.defaultPreset;
  const policy = session ? ctx.sandboxPolicy.resolve({session}) : ctx.permissionPresets.resolve(current);
  return {
    sessionId: session?.id ?? null,
    current,
    defaultPreset: catalog.defaultPreset,
    sandbox: session ? policy.mode : policy.sandbox,
    approval: session ? ctx.approval.effectivePolicy(session) : policy.approval,
    options: catalog.options.map(option => ({...option, ...ctx.permissionPresets.resolve(option.value)})),
  };
}

function* eventsOf(session) {
  for (let index = 0; index < session.seq; index++) {
    const event = session.eventAt(index);
    if (!event) throw new Error('Native session has an incomplete event sequence.');
    yield event;
  }
}

// Match the native headless adoption boundary and refuse to recover an unfinished
// turn as a side effect of opening settings. The normal turn driver owns recovery.
function assertEditable(header, events, cwd) {
  if (header.agentPreset !== undefined || header.origin === 'subagent' || header.parentSession !== undefined)
    throw new Error('Open this conversation in its native web interface to change permissions.');
  if (typeof header.cwd !== 'string' || header.cwd !== cwd)
    throw new Error('Permission settings must run in the conversation workspace.');
  let openTurn = false;
  for (const event of events) {
    if (event.type === 'agent-preset/selected')
      throw new Error('This conversation uses a web preset; change its permissions in the web interface.');
    if (event.type === 'turn/start') openTurn = true;
    if (event.type === 'turn/end') openTurn = false;
  }
  if (openTurn) throw new Error('This conversation has an unfinished turn. Resume it before changing permissions.');
}

function approvalDetails(request) {
  const details = {sessionId: request.agent.session.id, toolName: request.toolName};
  for (const key of ['callId', 'reason', 'displayReason'])
    if (request[key] !== undefined) details[key] = request[key];
  if (request.callId !== undefined) {
    const session = request.agent.session;
    for (let index = session.seq - 1; index >= 0; index--) {
      const event = session.eventAt(index);
      if (event?.type === 'tool/call' && event.data.callId === request.callId
          && event.data.name === request.toolName) {
        details.arguments = event.data.arguments;
        break;
      }
      if (event?.type === 'turn/start') break;
    }
  }
  return details;
}

async function controlOperation(ctx, config, channel) {
  if (config.sessionId === undefined) return permissionState(ctx);
  const cwd = ctx.get('fs') ? ctx.fs.processPath(await ctx.fs.resolve('.')) : process.cwd();
  const observation = await ctx.sessionQuery.observeSession(config.sessionId, {signal: channel.abort.signal});
  try { assertEditable(observation.header, observation.events, cwd); }
  finally { observation[Symbol.dispose](); }
  channel.abort.signal.throwIfAborted();
  if (ctx.agents.get(config.sessionId) !== undefined) throw new Error('This session is already active in this process.');
  // Native resume acquires its exclusive persistence writer lease. No task is
  // submitted and no provider is invoked. Native disposal releases the lease.
  const selection = ctx.agentDefaultModel.currentSelection();
  const handle = await ctx.agents.resume({resumeSessionId: config.sessionId,
    agentOptions: {provider: selection.provider, model: selection.model}, signal: channel.abort.signal});
  const {agent} = handle;
  await agent.whenIdle();
  assertEditable(agent.session.header, eventsOf(agent.session), cwd);
  if (['context', 'compact', 'tools', 'tools-reset', 'skill-check', 'skill-list'].includes(config.operation)) {
    assertIdleBoundary(agent);
    if (config.operation === 'skill-check' || config.operation === 'skill-list') {
      const service = ctx.get('qodeSkillPreflight');
      const result = config.operation === 'skill-list' ? await service.list({agent, signal: channel.abort.signal})
        : await service.check(config.skillName, {agent, signal: channel.abort.signal, reportPath: config.reportPath});
      return {schema: 'qode.native-command', version: 1, operation: config.operation, sessionId: agent.session.id, result};
    }
    const before = config.operation === 'compact'
      ? await ctx.get('qodeThreadSettings').context(agent, channel.abort.signal) : undefined;
    const execution = await ctx.commands.execute(agent, '/' + config.operation, [], channel.abort.signal);
    if (execution?.result?.kind !== 'success') throw new Error(execution?.result?.text || 'Native command unavailable.');
    if (!await ctx.sessions.flush(agent.session)) throw new Error('Native command progress could not be confirmed durable.');
    const result = config.operation === 'compact'
      ? await ctx.get('qodeThreadSettings').context(agent, channel.abort.signal) : JSON.parse(execution.result.text);
    return {schema: 'qode.native-command', version: 1, operation: config.operation, sessionId: agent.session.id,
      result, ...(before ? {before, message: execution.result.text} : {})};
  }
  if (config.operation === 'set') {
    if (!ctx.permissionPresets.names.includes(config.preset)) throw new Error('Choose an available native permission preset.');
    channel.abort.signal.throwIfAborted();
    // This is the same native command used by the web picker. It records its
    // command lifecycle and invokes the canonical permission and approval setters.
    const execution = await ctx.commands.execute(agent, `/permission ${config.preset}`, [], channel.abort.signal);
    if (execution?.result?.kind !== 'success')
      throw new Error(execution?.result?.text || 'Native permission command is unavailable.');
    if (!await ctx.sessions.flush(agent.session)) throw new Error('Native permission changes could not be confirmed durable.');
  }
  return permissionState(ctx, agent.session);
}

export function apply(ctx, input = {}) {
  const config = configuration(input);
  const channel = TerminalControlChannel.fromEnvironment();
  ctx.effect(() => () => channel.close());
  ctx.on('approval/request', request => channel.request(approvalDetails(request), request.signal));
  if (config.initialPreset !== undefined && !ctx.permissionPresets.names.includes(config.initialPreset)) {
    channel.close();
    throw new Error('Choose an available native permission preset.');
  }
  if (!channel.send({type: 'ready', version: 1})) throw new Error('Terminal permission control disconnected.');
  if (config.operation === 'turn') {
    let selected;
    ctx.on('session/created', session => {
      if (!rootSession(session) || (config.sessionId !== undefined && config.sessionId !== session.id) || selected) return;
      selected = session;
      if (config.initialPreset !== undefined) ctx.permissionPresets.set(session, config.initialPreset);
      channel.send({type: 'permissions', ...permissionState(ctx, session)});
    });
    ctx.provide('qodeTerminalControl', true);
    return;
  }
  const exit = ctx.get('appExit');
  if (typeof exit !== 'function') throw new Error('Native launcher exit service is unavailable.');
  const run = () => controlOperation(ctx, config, channel).then(async result => {
    await channel.sendAndFlush({type: 'result', result});
    channel.close();
    exit(0);
  }).catch(async error => {
    try { await channel.sendAndFlush({type: 'error', message: String(error?.message || error).slice(0, 2000)}); }
    catch { /* A disconnected controller cannot receive a result. */ }
    channel.close();
    exit(1);
  });
  if (['context', 'compact', 'tools', 'tools-reset', 'skill-check', 'skill-list'].includes(config.operation))
    ctx.inject(['qodeThreadSettings', 'qodeToolDiscovery',
      ...(['skill-check', 'skill-list'].includes(config.operation) ? ['qodeSkillPreflight'] : [])], run);
  else run();
}
