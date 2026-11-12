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
}
