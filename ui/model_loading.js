// Operation identity belongs to the server; refreshes never restart a load.
const activeModelPhases = new Set(['preparing', 'unloading', 'loading', 'cancelling', 'verifying', 'unknown']);
let modelRequestSerial = 0;
let reviewedAssessment = null, localModelCard = null, dismissedModelOperation = null, lastModelPhase = '';
function memorySize(bytes) { return typeof bytes === 'number' ? (bytes / 1073741824).toFixed(2) + ' GiB' : 'Unknown'; }
function renderModelOperation(operation) {
  if (operation && activeModelPhases.has(operation.phase) && localModelCard?.key === operation.key) localModelCard = null;
  const job = localModelCard || operation;
  if (!job || job.id && job.id === dismissedModelOperation) { $('model-loading-card').hidden = true; return; }
  $('model-loading-card').hidden = false;
  const phase = job.phase;
  $('model-loading-title').textContent = {preparing: 'Checking model', unloading: 'Releasing selected model',
    loading: 'Loading model', cancelling: 'Cancelling load', verifying: 'Verifying model',
    needs_confirmation: 'Review memory estimate', failed: 'Model change did not finish',
    unknown: 'Model state needs attention', cancelled: 'Model change cancelled', succeeded: 'Model ready'}[phase] || 'Model change';
  $('model-loading-message').textContent = job.message || '';
  $('model-loading-elapsed').textContent = job.elapsed_seconds != null ? Math.round(job.elapsed_seconds) + 's' : '';
  $('model-loading-progress').hidden = !['loading', 'cancelling', 'verifying', 'preparing', 'unloading'].includes(phase);
  if (typeof job.progress === 'number') $('model-loading-progress').value = Math.max(0, Math.min(1, job.progress));
  else $('model-loading-progress').removeAttribute('value');
  const assessment = job.assessment || reviewedAssessment;
  $('model-loading-memory').hidden = !assessment;
  if (assessment) {
    const estimate = assessment.estimate || {}, memory = estimate.memory || {}, host = job.host || assessment.host || {};
    $('model-loading-numbers').textContent = ['Estimated total: ' + memorySize(memory.totalBytes),
      'Estimated VRAM: ' + memorySize(memory.totalVramBytes), 'Available host RAM: ' + memorySize(host.available_ram),
      'Available GPU memory: ' + (host.gpus || []).map(gpu => memorySize(gpu.available)).join(', '),
      'Estimate confidence: ' + (memory.confidence || 'unknown')].join(' · ');
    const warnings = $('model-loading-warnings'); warnings.replaceChildren();
    for (const text of assessment.warnings || []) { const p = document.createElement('p'); p.textContent = text; warnings.append(p); }
  }
  const busy = activeModelPhases.has(phase);
  $('model-load-cancel').hidden = !busy && phase !== 'needs_confirmation';
  $('model-load-cancel').disabled = ['cancelling', 'unknown'].includes(phase) || !!job.cancel_requested || job.cancelable === false;
  $('model-load-anyway').hidden = phase !== 'needs_confirmation';
  $('model-load-retry').hidden = !['failed', 'cancelled'].includes(phase);
  $('model-load-restore').hidden = !['failed', 'cancelled', 'needs_confirmation'].includes(phase) || !job.previous_key;
  $('model-load-refresh').hidden = phase !== 'unknown';
  $('model-load-confirm').hidden = phase !== 'unknown';
  $('model-load-dismiss').hidden = busy || phase === 'needs_confirmation';
  if (operation && !localModelCard) {
    const signature = operation.id + ':' + phase;
    if (signature !== lastModelPhase && !busy) { lastModelPhase = signature; fetchModels(); }
  }
}
async function requestModelChange(key, assessment = null, acceptWarnings = false) {
  if (composerLocked()) return;
  const serial = ++modelRequestSerial;
  dismissedModelOperation = null; changingModel = true; closeModelMenu(); setBusy(false);
  localModelCard = {phase: 'preparing', key, message: 'Checking LM Studio settings and inference-host memory.'};
  renderModelOperation(null);
  try {
    if (!assessment) {
      const response = await fetch('/model/preflight', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({key})});
      assessment = await response.json(); if (!response.ok) throw Error(assessment.error);
    }
    if (serial !== modelRequestSerial) return;
    reviewedAssessment = assessment;
    if (assessment.warnings.length && !acceptWarnings) {
      localModelCard = {phase: 'needs_confirmation', key, previous_key: assessment.previous_key, assessment,
        message: 'Review the estimate before starting this model change.'};
      return;
    }
    localModelCard = {...(localModelCard || {}), key, phase: 'preparing', cancelable: false}; renderModelOperation(null);
    const response = await fetch('/model', {method: 'POST', headers: {'Content-Type': 'application/json'},
      body: JSON.stringify({key, assessment_id: assessment.id, accept_warnings: acceptWarnings})});
    const job = await response.json();
    if (serial !== modelRequestSerial) return;
    if (!response.ok) throw Error(job.error);
    localModelCard = null; runtimeInfo.model_operation = job; runtimeInfo.busy = activeModelPhases.has(job.phase);
    status('Model change started. Your conversation and draft are preserved.');
  } catch (error) {
    if (serial !== modelRequestSerial) return;
    localModelCard = {phase: 'failed', key, previous_key: assessment?.previous_key, message: error.message};
    status('Cannot change model: ' + error.message);
  } finally {
    if (serial === modelRequestSerial) {
      changingModel = false; await refreshRuntime();
      if (serial === modelRequestSerial) { renderModelOperation(runtimeInfo.model_operation); setBusy(false); }
    }
  }
}
function currentModelOperation() { return localModelCard || runtimeInfo.model_operation; }
async function modelOperationAction(route, extra = {}) {
  const job = runtimeInfo.model_operation;
  if (!job?.id) return;
  try {
    const response = await fetch(route, {method: 'POST', headers: {'Content-Type': 'application/json'},
      body: JSON.stringify({id: job.id, ...extra})});
    const result = await response.json(); if (!response.ok) throw Error(result.error);
    runtimeInfo.model_operation = result; await refreshRuntime();
  } catch (error) { status(error.message); }
}
$('model-load-cancel').onclick = () => {
  if (localModelCard) { modelRequestSerial++; changingModel = false; localModelCard = null; reviewedAssessment = null; renderModelOperation(null); setBusy(false); return; }
  return modelOperationAction('/model/cancel');
};
$('model-load-anyway').onclick = () => {
  const job = currentModelOperation(), assessment = job.assessment;
  return requestModelChange(job.key, assessment, true);
};
$('model-load-retry').onclick = () => requestModelChange(currentModelOperation().key);
$('model-load-restore').onclick = () => requestModelChange(currentModelOperation().previous_key);
$('model-load-refresh').onclick = () => modelOperationAction('/model/reconcile');
$('model-load-confirm').onclick = () => modelOperationAction('/model/reconcile', {confirm_stopped: true});
$('model-load-dismiss').onclick = () => {
  dismissedModelOperation = runtimeInfo.model_operation?.id; localModelCard = null; reviewedAssessment = null;
  renderModelOperation(runtimeInfo.model_operation);
};
