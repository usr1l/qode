// A local tool catalog projection; DeepSeek owns execution, approvals and history.
import {createRequire} from 'node:module';
import {pathToFileURL} from 'node:url';
import {availableGroups, discoveryText, GROUPS, GROUP_NAMES, LOADER, SEARCHER, resolveToolPolicy, selectCatalog} from './catalog.mjs';
import {directChat} from '../thread-settings/lifecycle.mjs';
import {checkpointReadCatalog} from './checkpoint-read.mjs';
import {searchCatalog} from './search.mjs';
import {assertIdleBoundary} from '../idle-boundary.mjs';

export const inject = ['tools', 'systemPrompt', 'sessionProjections', 'qodeThreadSettings', 'qodeSharedModel', 'sessions'];
const RECORD = 'plugin:qode/tool-selection';
const PROJECTION = 'qodeToolSelection';

export async function apply(ctx, config = {}) {
  const require = createRequire(config.runtimePackage ?? process.env.QODE_DSH_PACKAGE);
  const {defineTool} = await import(pathToFileURL(require.resolve('@deepseek-ai/dsh-tools')));
  const withCheckpointRead = checkpointReadCatalog(ctx, defineTool);
  const {appendPluginRecord, pluginRecordOf} = await import(pathToFileURL(require.resolve('@deepseek-ai/dsh-session')));
  const projectionRequire = createRequire(require.resolve('@deepseek-ai/dsh-session-projection'));
  const {z} = await import(pathToFileURL(projectionRequire.resolve('zod')));
  const stateSchema = z.object({groups: z.array(z.enum(GROUP_NAMES)).max(GROUP_NAMES.length)}).strict();
  ctx.sessionProjections.register({key: PROJECTION, stateSchema, stateVersion: 1,
    init: () => ({groups: []}),
    apply(state, event) {
      const record = pluginRecordOf(event);
      return record?.type === RECORD ? stateSchema.parse(record.data) : state;
    }});
  const selections = agent => ctx.sessionProjections.stateOf(agent.session, PROJECTION).groups;
  const catalogs = new WeakMap();
  const registrations = new WeakMap();
  const ownedNames = new Set([LOADER, SEARCHER]);
  const clear = agent => {
    catalogs.delete(agent);
    registrations.get(agent)?.();
    registrations.delete(agent);
  };
  const fullCatalog = (assembly, agent) => {
    const owned = agent && registrations.has(agent);
    if (agent) clear(agent);
    return owned ? {...assembly, tools: assembly.tools.filter(tool => !ownedNames.has(tool.name))} : assembly;
  };
  const catalogFor = exec => {
    exec.signal.throwIfAborted();
    const catalog = catalogs.get(exec.agent);
    if (!catalog) throw new Error('On-demand tools are unavailable in this mode.');
    return catalog;
  };
  const activate = (exec, requested, catalog) => {
    exec.signal.throwIfAborted();
    const previous = selections(exec.agent);
    const groups = GROUP_NAMES.filter(name => previous.includes(name) || requested.includes(name));
    if (groups.join() !== previous.join()) appendPluginRecord(exec.agent.session, RECORD, {groups});
    return {loaded: requested, tools: catalog.tools.filter(tool => requested.some(name => GROUPS[name].tools.includes(tool.name)))
      .map(tool => tool.name), message: 'Available in the next request. Native permissions still apply.'};
  };
  ctx.provide('qodeToolDiscovery', {
    async snapshot(agent, signal) {
      const preferences = await ctx.qodeThreadSettings.inspectPreferences(agent, signal);
      const policy = resolveToolPolicy(preferences);
      const header = agent.session.requestHeader();
      const admitted = header?.tools?.map(tool => tool.name) ?? [];
      let resetAllowed = true, resetReason = null;
      try { assertIdleBoundary(agent); }
      catch (error) { resetAllowed = false; resetReason = String(error.message); }
      return {schema: 'qode.tool-policy', version: 1,
        configured_policy: policy.policy, configured_label: policy.label,
        tool_loading: policy.loading, tool_catalog: policy.catalog,
        default_groups: policy.default_groups, core_tools: policy.core_tools,
        discovered_groups: [...selections(agent)],
        last_admitted_tools: admitted.slice(0, 256), dropped_tool_names: Math.max(0, admitted.length - 256),
        admitted_basis: header ? 'last-native-request-header' : 'no-request-yet',
        projection_scope: 'terminal-and-standard-web',
        projection_observed_in_process: catalogs.has(agent), automatic_expiry: false,
        reset_allowed: resetAllowed, reset_reason: resetReason,
        permissions: 'Native execution permissions and approvals still apply.'};
    },
    async reset(agent, signal) {
      assertIdleBoundary(agent);
      return agent.runMaintenance(async maintenanceSignal => {
        signal?.throwIfAborted(); maintenanceSignal.throwIfAborted();
        assertIdleBoundary(agent);
        const previous = selections(agent);
        if (previous.length) appendPluginRecord(agent.session, RECORD, {groups: []});
        return {reset: previous, automatic_expiry: false,
          message: 'Discovered groups reset. Core tools, discovery and explicit task overrides still apply.'};
      });
    },
  });
  ctx.inject(['commands'], async commandContext => {
    const {CommandDefinitionId} = await import(pathToFileURL(require.resolve('@deepseek-ai/dsh-commands/brand')));
    commandContext.commands.register({definitionId: CommandDefinitionId('@qode/tools'), name: 'tools',
      description: 'Inspect configured tool policy and last-admitted tools',
      async handler(invocation) {
        if (invocation.rawInput.trim()) return {kind: 'error', text: 'Usage: /tools (no arguments)'};
        return {kind: 'success', text: JSON.stringify(await ctx.qodeToolDiscovery.snapshot(invocation.agent, invocation.signal))};
      }});
    commandContext.commands.register({definitionId: CommandDefinitionId('@qode/tools-reset'), name: 'tools-reset',
      description: 'Reset discovered tool groups at an idle boundary',
      async handler(invocation) {
        if (invocation.rawInput.trim()) return {kind: 'error', text: 'Usage: /tools-reset (no arguments)'};
        const result = await ctx.qodeToolDiscovery.reset(invocation.agent, invocation.signal);
        if (!await ctx.sessions.flush(invocation.agent.session))
          throw new Error('The tool-group reset could not be confirmed durable. Inspect state before retrying.');
        return {kind: 'success', text: JSON.stringify(result)};
      }});
  });
  const output = {schema: {type: 'object', properties: {}, additionalProperties: true},
    render: (_args, value) => [{type: 'text', text: JSON.stringify(value)}]};
  const loader = defineTool({name: LOADER,
    description: 'Load named capability groups for the next request. Use search_tools to find tools by task.',
    parameters: {groups: {type: 'array', required: true, items: {type: 'string', enum: GROUP_NAMES},
      description: 'One or more available group names.'}},
    output, isConcurrencySafe: () => false,
    async execute(args, exec) {
      const catalog = catalogFor(exec);
      if (!Array.isArray(args?.groups) || args.groups.length < 1 || args.groups.length > GROUP_NAMES.length
          || args.groups.some(name => !catalog.available.includes(name)))
        throw new Error('Choose one or more available groups: ' + catalog.available.join(', '));
      return activate(exec, args.groups, catalog);
    }});
  const searcher = defineTool({name: SEARCHER,
    description: 'Find and load tools by task or exact name, e.g. "edit files", "run tests", "browser". Available next request; no action is executed.',
    parameters: {query: {type: 'string', required: true, description: 'Capability to find (1-256 characters).'}},
    output, isConcurrencySafe: () => false,
    async execute(args, exec) {
      const catalog = catalogFor(exec);
      const found = searchCatalog(catalog.tools, args?.query, {visible_tools: catalog.visible_tools});
      if (!found.matches.length) return {loaded: [], matches: [],
        message: 'No matching tools. Try a specific task or exact tool name, or load a listed group.'};
      const result = activate(exec, found.groups, catalog);
      return {...result, matches: found.matches,
        message: found.groups.length ? result.message : 'Already available in the current request. Native permissions still apply.'};
    }});
  // DSH claims incoming messages before assembling each step, including steps
  // that only continue a tool call. Age observations only for a real user input.
  const incomingUsers = new WeakSet();
  ctx.on('agent/inbox/claimed', ({agent, message}) => {
    if (message.source?.kind === 'user') incomingUsers.add(agent);
  });
  ctx.on('system-prompt/assemble', async (_assembly, context, next) => {
    const agent = context.agent;
    const incomingUser = incomingUsers.delete(agent);
    const collected = await next();
    // PTC exposes a transport instead of direct tools. Other presets can supply
    // complete prompts and alternate dispatchers; leave their composition intact.
    const supported = collected.variables.provider === 'qode-local' && directChat(ctx, agent, collected.tools);
    const assembly = await withCheckpointRead(collected, agent, supported, incomingUser);
    if (!supported) return fullCatalog(assembly, agent);
    // Preserve an existing custom tool with the same name instead of shadowing it.
    if (!registrations.has(agent) && assembly.tools.some(tool => ownedNames.has(tool.name))) return assembly;
    const preferences = await ctx.qodeThreadSettings.preferences(agent, context.signal);
    const policy = resolveToolPolicy(preferences);
    if (policy.loading === 'eager') {
      return fullCatalog(assembly, agent);
    }
    const tools = assembly.tools.filter(tool => !ownedNames.has(tool.name));
    // Register only in supported agent scopes. PTC/custom compositions never
    // inherit a loader that cannot serve them. The current assembly was
    // collected before registration, so admit its canonical native schema now.
    if (!registrations.has(agent)) {
      const disposers = [agent.ctx.tools.register(loader), agent.ctx.tools.register(searcher)];
      registrations.set(agent, () => disposers.forEach(dispose => dispose()));
    }
    const schemas = ctx.tools.schemas(agent).filter(tool => ownedNames.has(tool.name));
    if (schemas.length !== ownedNames.size) throw new Error('Native tool discovery registration is unavailable.');
    const available = availableGroups(tools);
    const groups = [...new Set([...selections(agent), ...policy.default_groups])];
    const selected = selectCatalog({...assembly, tools: [...tools, ...schemas]}, groups, policy);
    catalogs.set(agent, {tools, available, visible_tools: selected.tools.map(tool => tool.name)});
    return {...selected, sections: [...selected.sections,
      {name: 'qode-tool-discovery', text: discoveryText(tools, groups, policy)}]};
  }, {prepend: true});
  ctx.tools.guard(exec => {
    // Nested workflow dispatch retains native capability restrictions. The
    // guard applies to direct calls and their current admitted request only.
    if (!exec.agent || exec.parent !== undefined || !catalogs.has(exec.agent)) return;
    const header = exec.agent.session.requestHeader();
    if (header?.config.provider === 'qode-local' && !header.tools?.some(tool => tool.name === exec.name))
      return 'TOOL_NOT_LOADED: use search_tools or load_tools for this capability, then wait for the next request.';
  });
}
