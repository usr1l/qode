// Numerical observations only. Native sessions own summaries and replacements.
const count = value => Number.isSafeInteger(value) && value >= 0 ? value : null;

export function contextPolicy(settings) {
  const messageBudget = settings.effective_context_tokens - settings.max_output_tokens;
  const headroom = Math.min(1024, Math.floor(messageBudget / 8));
  return {messageBudget, headroom,
    threshold: Math.min(settings.effective_context_tokens * .8, messageBudget - headroom),
    retain: Math.floor(messageBudget * .16),
    summaryMaximum: Math.min(settings.max_output_tokens, 2048, Math.max(1, Math.floor(messageBudget / 4)))};
}

export function contextSnapshot(measurement, settings, lastCompaction = null) {
  const policy = contextPolicy(settings);
  const total = count(measurement?.totalTokens), surface = count(measurement?.surfaceTokens);
  return {schema: 'qode.context', version: 1, measurement_basis: 'native-estimate',
    accounting: 'Native session and last assembled header; backend tokenizer/template unvalidated.',
    total_tokens: total, surface_tokens: surface,
    envelope_tokens: total !== null && surface !== null ? Math.max(0, total - surface) : null,
    context_tokens: settings.context_tokens,
    effective_context_tokens: settings.effective_context_tokens,
    loaded_context_tokens: settings.loaded_context_tokens,
    loaded_parallel_predictions: count(settings.loaded_parallel_predictions),
    concurrent_context_basis: 'Full context per active chat is unverified; configured slots do not prove active requests.',
    max_output_tokens: settings.max_output_tokens,
    trigger_tokens: Math.floor(policy.threshold), headroom_tokens: policy.headroom,
    retained_tokens: policy.retain, summary_max_tokens: policy.summaryMaximum,
    last_compaction: lastCompaction};
}

export async function observeContextOperation({agent, trigger, measure, signal,
    operation, notify = () => {}, remember = () => {}, clock = () => performance.now()}) {
  const safeMeasure = () => { try { return count(measure().totalTokens); } catch { return null; } };
  const before = safeMeasure(), generation = agent.session.surface.replaceGeneration;
  const started = clock();
  const event = phase => ({phase, trigger, before_tokens: before, after_tokens: safeMeasure(),
    measurement_basis: 'native-estimate', duration_ms: Math.max(0, clock() - started),
    durable_progress: agent.session.surface.replaceGeneration > generation});
  // Observation cannot prevent a native operation from settling or being saved.
  const publish = value => { try { notify(value); } catch { /* Numeric observer unavailable. */ } };
  publish(event('started'));
  let phase = 'completed';
  try { return await operation(); }
  catch (error) { phase = signal?.aborted ? 'cancelled' : 'failed'; throw error; }
  finally {
    const final = event(phase);
    remember(final);
    publish(final);
  }
}
