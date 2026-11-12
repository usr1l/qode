// Qode's one-model policy. Only in-memory local-provider metadata is refreshed.
import {createRequire} from 'node:module';
import {pathToFileURL} from 'node:url';

export const inject = ['loader', 'llm'];

export async function apply(ctx, config) {
  const require = createRequire(process.env.QODE_DSH_PACKAGE);
  const {updateVolatile, createVolatile} = await import(pathToFileURL(require.resolve('@deepseek-ai/cosmokit')));
  const provider = [...ctx.fiber.entry.parent.tree.entries()].find(entry => entry.options.id === 'llm-pi-ai');
  if (!provider) throw new Error('Qode local provider is missing');
  if (!provider.fiber) await provider.init();
  await provider.fiber.await();
  let state = {status: 'checking', model: null, models: [], message: 'Checking loaded model'};
  let pending, changed = '', checked = 0, stopped = false;
  const lifetime = new AbortController();

  function updateModels(models) {
    const signature = JSON.stringify(models);
    if (signature === changed) return;
    const providers = provider.fiber.config.providers;
    const next = provider.moduleNamespace.Config({providers: {
      ...providers.get(), 'qode-local': {...providers.get()['qode-local'], models},
    }});
    // Same validated volatile update used by the pinned native Loader, without
    // writing a user profile or restarting agents. The adapter freezes in-flight calls.
    updateVolatile(providers, next.providers);
    const defaults = [...ctx.fiber.entry.parent.tree.entries()].find(entry => entry.options.id === 'agent-default-model');
    if (models.length === 1 && defaults?.fiber?.config?.model)
      updateVolatile(defaults.fiber.config.model, createVolatile(models[0].id));
    provider.fiber.ctx.emit('loader/volatile-update', [['providers']]);
    changed = signature;
  }

  async function refresh() {
    if (stopped) throw new Error('Model status closed');
    if (pending) return pending;
    if (Date.now() - checked < 200) return state;
    pending = (async () => {
      try {
        const response = await fetch(config.endpoint + '/models', {
          signal: AbortSignal.any([lifetime.signal, AbortSignal.timeout(4000)]),
        });
        if (!response.ok) throw new Error(response.status === 409 ?
          'Model change or recovery is in progress' : 'Model server is unavailable');
        const text = await response.text();
        if (text.length > 524288) throw new Error('Model status exceeded its limit');
        const data = JSON.parse(text);
        if (!data.qode || !Array.isArray(data.data)) throw new Error('Invalid model status');
        updateModels(data.data);
        state = data.qode;
      } catch (error) {
        state = {status: 'unavailable', model: null, models: [], message: String(error.message || error)};
      } finally { checked = Date.now(); pending = undefined; }
      return state;
    })();
    return pending;
  }

  ctx.provide('qodeSharedModel', {refresh, current: () => state});
  ctx.on('agent/request', async (_payload, next) => {
    const request = await next();
    if (request.provider !== 'qode-local') return request;
    const current = await refresh();
    if (!current.model) throw new Error(current.message);
    return {...request, model: current.model.id};
  }, {prepend: true});
  ctx.on('system-prompt/assemble', async (_assembly, _context, next) => {
    const assembled = await next();
    if (assembled.variables?.provider !== 'qode-local') return assembled;
    const current = await refresh();
    return current.model ? {...assembled, variables: {...assembled.variables, model: current.model.id}} : assembled;
  }, {prepend: true});
  await refresh();
  // Browser composers and the terminal monitor own their visible status polls.
  // Headless tasks refresh at assembly and admission, including after long tools.
  ctx.on('dispose', () => { stopped = true; lifetime.abort(); });
}
