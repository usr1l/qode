// Native tools, persistence and step admission retain execution ownership.
import {createRequire} from 'node:module';
import {pathToFileURL} from 'node:url';
import {localRetrieval, RetrievalFeedback, retrievalKey, researchFeedback} from './policy.mjs';
import {applyWebImageProjection} from './web-images.mjs';
import {applyScoreboardProjection} from './scoreboards.mjs';
import {applyScoreboardSourceProjection} from './scoreboard-sources.mjs';
export const inject = ['tools', 'agents'];

export async function apply(ctx, config) {
  const require = createRequire(config.runtimePackage);
  const spill = await import(pathToFileURL(require.resolve('@deepseek-ai/dsh-spill-policy')));
  // The native policy preserves full output in its private spill store and
  // changes only model-facing previews; canonical tool values remain intact.
  spill.apply(ctx, {maxInlineTokens: 2048});
  const states = new WeakMap();
  const local = agent => agent && (agent.session.requestHeader()?.config.provider ?? agent.options.provider) === 'qode-local';
  applyWebImageProjection(ctx, local);
  applyScoreboardProjection(ctx, local);
  applyScoreboardSourceProjection(ctx, local);
  ctx.on('session/event', (session, event) => {
    if (event.type !== 'turn/start') return;
    const agent = ctx.agents.get(session.id);
    if (local(agent)) states.set(agent, new RetrievalFeedback());
  });
  ctx.on('tools/post-execute', async (exec, result, next) => {
    const state = states.get(exec.agent);
    const decision = await next();
    if (!state || decision.kind !== 'accept' || Object.hasOwn(decision, 'value')) return decision;
    const cwd = ['grep', 'glob'].includes(exec.name) ? ctx.get('workingDirectory')?.get(exec.agent.session) : undefined;
    const retrieval = localRetrieval(exec.name, exec.arguments, result, cwd);
    const key = retrieval ? null : retrievalKey(exec.name, exec.arguments);
    const observation = state.observeLocal(retrieval) ?? (key ? state.observe(key, result) : undefined);
    const content = decision.content ?? result.content;
    if (!observation || !Array.isArray(content)) return decision;
    try { ctx.get('qodeDiagnostics')?.researchObservation(exec.agent, observation); }
    catch { /* Presentation cannot change a native tool outcome. */ }
    return {...decision, content: [...content, {type: 'text', text: researchFeedback(observation)}]};
  }, {prepend: true});
}
