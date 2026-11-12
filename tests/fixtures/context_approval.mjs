// Probe native maintenance admission while the real approval request is pending.
import {appendFileSync} from 'node:fs';
export const inject = ['commands', 'approval'];
export function apply(ctx, config) {
  ctx.on('approval/request', async (request, next) => {
    const before = ctx.approval.effectivePolicy(request.agent.session);
    let result;
    try {
      const execution = await ctx.commands.execute(request.agent, '/compact', [], request.signal);
      result = execution.result;
    } catch (error) {
      result = {kind: 'exception', text: error.code ?? error.name + ': ' + error.message};
    }
    appendFileSync(config.path, JSON.stringify({result, before,
      after: ctx.approval.effectivePolicy(request.agent.session)}) + '\n', {mode: 0o600});
    return next();
  }, {prepend: true});
}
