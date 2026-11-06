// A local tool catalog projection; DeepSeek owns execution, approvals and history.
import {createRequire} from 'node:module';
import {pathToFileURL} from 'node:url';
import {availableGroups, discoveryText, GROUPS, GROUP_NAMES, LOADER, selectCatalog} from './catalog.mjs';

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
  const clear = agent => {
    catalogs.delete(agent);
    registrations.get(agent)?.();
    registrations.delete(agent);
  };
  const fullCatalog = (assembly, agent) => {
    const owned = agent && registrations.has(agent);
    if (agent) clear(agent);
    return owned ? {...assembly, tools: assembly.tools.filter(tool => tool.name !== LOADER)} : assembly;
  };
  const loader = defineTool({name: LOADER,
    description: 'Load optional capability groups for the next request. See the available groups in the system instructions. This does not execute their tools.',
    parameters: {groups: {type: 'array', required: true, items: {type: 'string', enum: GROUP_NAMES},
      description: 'One or more available group names. Repeated loading is harmless.'}},
    output: {schema: {type: 'object', properties: {}, additionalProperties: true},
      render: (_args, value) => [{type: 'text', text: JSON.stringify(value)}]},
    isConcurrencySafe: () => false,
    async execute(args, exec) {
      exec.signal.throwIfAborted();
      const catalog = catalogs.get(exec.agent);
      if (!catalog) throw new Error('On-demand tools are unavailable in this mode.');
      if (!Array.isArray(args?.groups) || args.groups.length < 1 || args.groups.length > GROUP_NAMES.length
          || args.groups.some(name => !catalog.available.includes(name)))
        throw new Error('Choose one or more available groups: ' + catalog.available.join(', '));
      const previous = selections(exec.agent);
      const groups = GROUP_NAMES.filter(name => previous.includes(name) || args.groups.includes(name));
      if (groups.join() !== previous.join()) appendPluginRecord(exec.agent.session, RECORD, {groups});
      return {loaded: args.groups, tools: catalog.tools.filter(tool => args.groups.some(name => GROUPS[name].tools.includes(tool.name)))
        .map(tool => tool.name), message: 'Available in the next request. Native permissions still apply.'};
    }});
  ctx.on('system-prompt/assemble', async (_assembly, context, next) => {
    const assembly = await next();
    const agent = context.agent;
    // PTC exposes a transport instead of direct tools. Other presets can supply
    // complete prompts and alternate dispatchers; leave their composition intact.
    const preset = agent && ctx.get('agentPresets')?.composedPreset(agent.ctx);
    if (!agent || assembly.variables.provider !== 'qode-local'
        || agent.session.header.origin === 'subagent' || agent.session.header.parentSession !== undefined
        || preset !== undefined && preset !== 'standard' || assembly.tools.some(tool => tool.name === 'run_code')) {
      return fullCatalog(assembly, agent);
    }
    // Preserve an existing custom tool with the same name instead of shadowing it.
    if (!registrations.has(agent) && assembly.tools.some(tool => tool.name === LOADER)) return assembly;
    const preferences = await ctx.qodeThreadSettings.preferences(agent, context.signal);
    if ((preferences.tool_loading ?? 'lazy') === 'eager') {
      return fullCatalog(assembly, agent);
    }
    const tools = assembly.tools.filter(tool => tool.name !== LOADER);
    // Register only in supported agent scopes. PTC/custom compositions never
    // inherit a loader that cannot serve them. The current assembly was
    // collected before registration, so admit its canonical native schema now.
    if (!registrations.has(agent)) registrations.set(agent, agent.ctx.tools.register(loader));
    const loaderSchema = ctx.tools.schemas(agent).find(tool => tool.name === LOADER);
    if (!loaderSchema) throw new Error('Native tool discovery registration is unavailable.');
    const available = availableGroups(tools);
    catalogs.set(agent, {tools, available});
    const groups = selections(agent);
    const selected = selectCatalog({...assembly, tools: [...tools, loaderSchema]}, groups);
    return {...selected, sections: [...selected.sections,
      {name: 'qode-tool-discovery', text: discoveryText(tools, groups)}]};
  }, {prepend: true});
  ctx.tools.guard(exec => {
    // Nested workflow dispatch retains native capability restrictions. The
    // guard applies to direct calls and their current admitted request only.
    if (!exec.agent || exec.parent !== undefined || !catalogs.has(exec.agent)) return;
    const header = exec.agent.session.requestHeader();
    if (header?.config.provider === 'qode-local' && !header.tools?.some(tool => tool.name === exec.name))
      return 'TOOL_NOT_LOADED: call load_tools for this capability, then wait for the next request.';
  });
}
