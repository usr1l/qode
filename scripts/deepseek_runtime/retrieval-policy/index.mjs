// Native tools, persistence and step admission retain execution ownership.
import {createRequire} from 'node:module';
import {pathToFileURL} from 'node:url';
import {RetrievalBudget, retrievalKey, stopped} from './policy.mjs';
import {installSpillPolicy} from './preview.mjs';
export const inject = ['tools', 'agents'];

export async function apply(ctx, config) {
  const require = createRequire(config.runtimePackage);
  const spill = await import(pathToFileURL(require.resolve('@deepseek-ai/dsh-spill-policy')));
  const local = agent => agent && (agent.session.requestHeader()?.config.provider ?? agent.options.provider) === 'qode-local';
  // The native policy preserves full output in its private spill store and
  // changes only model-facing previews; canonical tool values remain intact.
  if (config.structuralPreviewTokens) {
    const {estimateContent} = await import(pathToFileURL(require.resolve('@deepseek-ai/dsh-token-meter/estimate')));
    installSpillPolicy(spill, ctx, {maxInlineTokens: 2048, structuralPreviewTokens: config.structuralPreviewTokens},
      estimateContent, exec => local(exec.agent));
  } else spill.apply(ctx, {maxInlineTokens: 2048});
  const states = new WeakMap();
  ctx.on('session/event', (session, event) => {
    if (event.type !== 'turn/start') return;
    const agent = ctx.agents.get(session.id);
    if (local(agent)) states.set(agent, Object.assign(new RetrievalBudget(), {pending: new Set()}));
  });
  ctx.tools.guard(exec => {
    if (!local(exec.agent)) return;
    const key = retrievalKey(exec.name, exec.arguments);
    if (!key) return;
    const state = states.get(exec.agent);
    if (!state) return;
    const reason = state.begin(key);
    if (reason) return stopped(reason);
    state.pending.add(exec.token);
  });
  ctx.on('tools/result', (exec, result) => {
    const state = states.get(exec.agent);
    if (state?.pending.delete(exec.token)) state.settle(result);
  });
  ctx.on('agent/pre-step', async (request, next) => {
    const reason = states.get(request.agent)?.reason;
    if (reason) throw new Error(stopped(reason));
    return next();
  }, {prepend: true});
}
