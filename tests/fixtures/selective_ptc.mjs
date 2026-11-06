// Test-only trusted selection. Native services own SDK generation and dispatch.
import {appendFileSync} from 'node:fs';
export const inject = ['tools'];
export function apply(ctx, config) {
  if (!['native', 'ptc'].includes(config.mode)) throw Error('Unsupported fixture mode');
  ctx.on('agent/created', ({agent}) => {
    if (config.mode === 'ptc') agent.ctx.tools.presentAs('ptc');
    const full = agent.ctx.tools.sdkSchemas(agent).map(tool => tool.name);
    if (config.allow) agent.ctx.tools.restrict({allow: config.allow});
    appendFileSync(config.path, JSON.stringify({mode: config.mode, full,
      selected: agent.ctx.tools.sdkSchemas(agent).map(tool => tool.name)}) + '\n');
  });
  if (config.observeAssembly) ctx.on('system-prompt/assemble', async (_assembly, context, next) => {
    const assembly = await next();
    appendFileSync(config.path, JSON.stringify({type: 'assembly',
      preset: context.agent && ctx.get('agentPresets')?.composedPreset(context.agent.ctx),
      origin: context.agent?.session.header.origin,
      parent: context.agent?.session.header.parentSession,
      mode: context.agent && context.agent.ctx.tools.modeFor(context.agent),
      same_tools: context.agent && context.agent.ctx.tools === ctx.tools,
      provider: assembly.variables.provider,
      sections: assembly.sections.map(section => section.name),
      tools: assembly.tools.map(tool => tool.name)}) + '\n');
    return assembly;
  }, {prepend: true});
}
