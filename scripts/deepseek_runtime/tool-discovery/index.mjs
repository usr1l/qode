// A local tool catalog projection; DeepSeek owns execution, approvals and history.
import {createRequire} from 'node:module';
import {pathToFileURL} from 'node:url';
import {availableGroups, discoveryText, GROUPS, GROUP_NAMES, LOADER, SEARCHER, selectCatalog} from './catalog.mjs';
import {searchCatalog} from './search.mjs';
import {ptcAdmission, ptcCatalog} from './ptc.mjs';

export const inject = ['tools', 'systemPrompt', 'sessionProjections', 'qodeThreadSettings'];
const RECORD = 'plugin:qode/tool-selection';
const PROJECTION = 'qodeToolSelection';

export async function apply(ctx, config = {}) {
  const require = createRequire(config.runtimePackage ?? process.env.QODE_DSH_PACKAGE);
  const {defineTool} = await import(pathToFileURL(require.resolve('@deepseek-ai/dsh-tools')));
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
  const ptc = ptcCatalog(ctx);
  const ownedNames = new Set([LOADER, SEARCHER]);
  const clear = agent => {
    catalogs.delete(agent);
    registrations.get(agent)?.();
    registrations.delete(agent);
  };
  const fullCatalog = (assembly, agent, context) => {
    const owned = agent && registrations.has(agent);
    if (agent) clear(agent);
    const full = owned ? {...assembly, tools: assembly.tools.filter(tool => !ownedNames.has(tool.name))} : assembly;
    return owned && config.ptcLazyDiscovery === true && context && agent.ctx.tools.modeFor(agent) === 'ptc'
      ? ptc.render(full, context) : full;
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
      const found = searchCatalog(catalog.tools, args?.query);
      if (!found.matches.length) return {loaded: [], matches: [],
        message: 'No matching tools. Try a specific task or exact tool name, or load a listed group.'};
      const result = activate(exec, found.groups, catalog);
      return {...result, matches: found.matches,
        message: found.groups.length ? result.message : 'Already available in the current request. Native permissions still apply.'};
    }});
  ctx.on('system-prompt/assemble', async (_assembly, context, next) => {
    const assembly = await next();
    const agent = context.agent;
    // PTC exposes a transport instead of direct tools. Other presets can supply
    // complete prompts and alternate dispatchers; leave their composition intact.
    const preset = agent && ctx.get('agentPresets')?.composedPreset(agent.ctx);
    const isPtc = assembly.tools.some(tool => tool.name === 'run_code');
    const lazyPtc = config.ptcLazyDiscovery === true && isPtc && agent?.ctx.tools.modeFor(agent) === 'ptc';
    if (!agent || assembly.variables.provider !== 'qode-local'
        || agent.session.header.origin === 'subagent' || agent.session.header.parentSession !== undefined
        || preset !== undefined && preset !== 'standard' && !(lazyPtc && preset === 'ptc') || isPtc && !lazyPtc) {
      return fullCatalog(assembly, agent, agent && context);
    }
    const fullTools = lazyPtc ? ptc.collect(agent) : assembly.tools;
    // Preserve an existing custom tool with the same name instead of shadowing it.
    if (!registrations.has(agent) && fullTools.some(tool => ownedNames.has(tool.name))) return fullCatalog(assembly, agent, context);
    const preferences = await ctx.qodeThreadSettings.preferences(agent, context.signal);
    if ((preferences.tool_loading ?? 'lazy') === 'eager') {
      return fullCatalog(assembly, agent, context);
    }
    const tools = fullTools.filter(tool => !ownedNames.has(tool.name));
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
    catalogs.set(agent, {tools, available});
    const groups = selections(agent);
    const selected = selectCatalog({...assembly, tools: [...tools, ...schemas]}, groups);
    if (lazyPtc) {
      const projected = ptc.select({...selected, tools: assembly.tools}, context, selected.tools);
      catalogs.set(agent, {tools, available, mode: 'ptc', admitted: new Set(selected.tools.map(tool => tool.name))});
      return {...projected, sections: [...projected.sections, {name: 'qode-tool-discovery',
        text: 'Inside run_code, call tools.search_tools or tools.load_tools to discover capabilities. '
          + 'Return from that program and wait for the next request before using newly loaded bindings. '
          + discoveryText(tools, groups)}]};
    }
    return {...selected, sections: [...selected.sections,
      {name: 'qode-tool-discovery', text: discoveryText(tools, groups)}]};
  }, {prepend: true});
  ctx.tools.guard(exec => {
    const catalog = catalogs.get(exec.agent);
    if (catalog?.mode === 'ptc') {
      // The native monotonic guard applies to this agent's nested calls only.
      // Ancestor capability restrictions would unintentionally limit subagents.
      return ptcAdmission(catalog, exec);
    }
    // Nested workflow dispatch retains native capability restrictions. The
    // guard applies to direct calls and their current admitted request only.
    if (!exec.agent || exec.parent !== undefined || !catalogs.has(exec.agent)) return;
    const header = exec.agent.session.requestHeader();
    if (header?.config.provider === 'qode-local' && !header.tools?.some(tool => tool.name === exec.name))
      return 'TOOL_NOT_LOADED: use search_tools or load_tools for this capability, then wait for the next request.';
  });
}
