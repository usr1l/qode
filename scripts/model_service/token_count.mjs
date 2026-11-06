// Read-only counting of a final wire request using one already-loaded handle.
import {createHash} from 'node:crypto';
import {projectCapturedWire, projectedGenerationSuffix} from './token_projection.mjs';
const digest = value => createHash('sha256').update(value).digest('hex');

export async function countLoadedWire(client, wire, signal, project = projectCapturedWire) {
  const check = () => signal?.throwIfAborted();
  async function current() {
    check();
    const models = await client.llm.listLoaded();
    check();
    const local = [];
    for (const model of models) {
      const info = await model.getModelInfo();
      check();
      if (info.deviceIdentifier === null) local.push({model, info});
    }
    check();
    if (local.length !== 1 || local[0].info.identifier !== wire.model)
      throw Object.assign(Error('Loaded model changed.'), {code: 'MODEL_CHANGED'});
    const {model, info} = local[0];
    const load = await model.getLoadConfig();
    check();
    const prediction = await model.getBasePredictionConfig();
    check();
    const template = (load.promptTemplate ?? prediction.promptTemplate)?.jinjaPromptTemplate?.template;
    return {model, identity: JSON.stringify([info.identifier, info.modelKey ?? info.path,
      load.contextLength, template]), context: load.contextLength,
      templateHash: typeof template === 'string' ? digest(template) : null};
  }
  const before = await current();
  let projection;
  try { projection = project(wire, before.templateHash); }
  catch { return {status: 'unsupported', reason: 'UNVERIFIED_PROJECTION'}; }
  check();
  const rendered = projectedGenerationSuffix(
    await before.model.applyPromptTemplate(projection.history, projection.options), projection);
  check();
  const tokens = await before.model.countTokens(rendered);
  check();
  const after = await current();
  if (before.identity !== after.identity)
    throw Object.assign(Error('Loaded model or template changed.'), {code: 'MODEL_CHANGED'});
  if (!Number.isSafeInteger(tokens) || tokens < 0 || !Number.isSafeInteger(before.context) || before.context <= 0)
    throw Error('Invalid SDK token count or model capacity.');
  return {status: 'counted', input_tokens: tokens, model: wire.model,
    context_tokens: before.context, template_sha256: before.templateHash};
}
