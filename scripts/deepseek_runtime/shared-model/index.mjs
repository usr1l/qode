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
  let latest = {state: {status: 'checking', model: null, models: [], message: 'Checking loaded model'}};
  const turns = new WeakMap();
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

  async function read(fresh = false) {
    if (stopped) throw new Error('Model status closed');
    if (pending) return pending;
    if (!fresh && Date.now() - checked < 200) return latest;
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
        const binding = data._qode_model_binding;
        if (data.qode.model && (typeof binding !== 'string' || !/^[0-9a-f]{64}$/.test(binding)))
          throw new Error('Cannot verify the loaded model identity.');
        updateModels(data.data);
        latest = {state: data.qode, binding};
      } catch (error) {
        latest = {state: {status: 'unavailable', model: null, models: [], message: String(error.message || error)}};
      } finally { checked = Date.now(); pending = undefined; }
      return latest;
    })();
    return pending;
  }

  // Keep the binding out of browser status, volatile provider config and
  // native request headers. Fresh turns may follow an intentional switch.
  const refresh = async () => (await read()).state;
  async function capture(fresh = true) {
    const {state, binding} = await read(fresh);
    if (!state.model) throw new Error(state.message || 'Load one model before sending a message.');
    return {model: state.model, binding};
  }
  async function forTurn(agent, signal) {
    // The pinned loop uses one signal through tool steps and rebuilds, and
    // replaces it even for a queued next turn with no intervening idle event.
    if (!agent || !signal) throw new Error('Missing local model turn context.');
    signal.throwIfAborted();
    let turn = turns.get(signal);
    if (!turn) {
      turn = {agent, snapshot: capture()};
      turns.set(signal, turn);
    }
    const first = await turn.snapshot;
    if (turn.agent !== agent || (await capture(false)).binding !== first.binding)
      throw new Error('The loaded model changed during this turn. Send the message again.');
    return first;
  }

  ctx.provide('qodeSharedModel', {refresh, capture, forTurn, current: () => latest.state});
  ctx.on('agent/request', async ({agent, signal}, next) => {
    const request = await next();
    if (request.provider !== 'qode-local') return request;
    const {model} = await forTurn(agent, signal);
    return {...request, model: model.id};
  }, {prepend: true});
  ctx.on('system-prompt/assemble', async (assembly, {agent, signal}, next) => {
    // Capture before assembly, but the web session may override the default
    // provider downstream. Only a final local route requires a local model.
    let initial, unavailable;
    if (assembly.variables?.provider === 'qode-local' && agent && signal) {
      try { initial = await forTurn(agent, signal); }
      catch (error) { unavailable = error; }
    }
    const assembled = await next();
    if (assembled.variables?.provider !== 'qode-local') return assembled;
    if (unavailable) throw unavailable;
    const current = initial ?? (agent && signal ? await forTurn(agent, signal) : await refresh());
    return current.model ? {...assembled, variables: {...assembled.variables, model: current.model.id}} : assembled;
  }, {prepend: true});
  await refresh();
  // Browser composers and the terminal monitor own their visible status polls.
  // Headless tasks refresh at assembly and admission, including after long tools.
  ctx.on('dispose', () => { stopped = true; lifetime.abort(); });
}
