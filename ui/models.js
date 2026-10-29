// Show Q4 variants in this picker; the backend remains model-agnostic.
let changingModel = false, changingEffort = false, fetchingModels = false, modelInventory = null;

function modelSettingsBusy() { return changingModel || changingEffort; }
function selectedModel() {
  return modelInventory?.selected === runtimeInfo.model ? modelInventory.models.find(model => model.selected) : null;
}
function closeEffortMenu(focus = false) {
  $('effort-menu').hidden = true; $('effort-trigger').setAttribute('aria-expanded', 'false');
  if (focus) $('effort-trigger').focus();
}

function closeModelMenu(focus = false) {
  $('model-menu').hidden = true;
  $('composer-model').setAttribute('aria-expanded', 'false');
  if (focus) $('composer-model').focus();
}
function updateModelLabel() {
  const selected = selectedModel();
  $('model-label').textContent = changingModel ? 'Loading model…' : selected ?
    selected.name + ' · ' + selected.quantization : runtimeInfo.model || 'Local model';
  $('composer-model').title = 'Choose a local Q4 model. Current instance: ' + (runtimeInfo.model || 'unavailable');
  const options = selected?.reasoning?.options || [];
  const effort = options.find(option => option.value === runtimeInfo.reasoning_effort);
  $('effort-label').textContent = changingEffort ? 'Updating…' : effort?.label || 'Effort';
  $('effort-trigger').title = effort ? 'Reasoning effort: ' + effort.label : 'Select a model to choose reasoning effort';
  $('effort-trigger').setAttribute('aria-label', 'Reasoning effort: ' + (effort?.label || 'unavailable'));
}
function lockModelControls() {
  const locked = !!composerLocked();
  $('composer-model').disabled = locked;
  $('models-refresh').disabled = locked || fetchingModels;
  for (const button of $('model-options').children) button.disabled = locked || !button.modelAvailable;
  $('effort-trigger').disabled = locked || fetchingModels || !(selectedModel()?.reasoning?.options.length);
  for (const button of $('effort-options').children) button.disabled = locked;
  if (locked) { closeModelMenu(); closeEffortMenu(); }
  updateModelLabel();
}
function renderModels() {
  const box = $('model-options'); box.replaceChildren();
  const models = modelInventory?.models || [];
  for (const model of models) {
    const button = document.createElement('button'); button.className = 'model-option';
    button.modelAvailable = model.available; button.modelSelected = model.selected; button.setAttribute('role', 'menuitemradio');
    button.setAttribute('aria-checked', String(model.selected));
    const copy = document.createElement('span'), name = document.createElement('span'), details = document.createElement('span');
    copy.className = 'model-copy'; name.className = 'model-name'; name.textContent = model.name;
    details.className = 'model-details';
    details.textContent = [model.quantization, model.size_bytes ? (model.size_bytes / 1e9).toFixed(1) + ' GB' : '',
      model.loaded ? 'Loaded' : 'Downloaded', model.available ? '' : 'Context window too small'].filter(Boolean).join(' · ');
    copy.append(name, details);
    const check = document.createElement('span'); check.className = 'model-check'; check.setAttribute('aria-hidden', 'true');
    check.textContent = model.selected ? '✓' : '';
    button.append(copy, check); button.onclick = () => changeModel(model.key); box.append(button);
  }
  wireModelOptionKeys([...box.children], closeModelMenu);
  renderEfforts(); lockModelControls();
}
function wireModelOptionKeys(buttons, close) {
  buttons.forEach((button, index) => {
    button.onkeydown = event => {
      if (event.key === 'Escape') { event.preventDefault(); close(true); }
      if (event.key === 'ArrowDown' || event.key === 'ArrowUp') {
        event.preventDefault();
        const direction = event.key === 'ArrowDown' ? 1 : -1;
        for (let step = 1; step <= buttons.length; step++) {
          const next = buttons[(index + direction * step + buttons.length) % buttons.length];
          if (!next.disabled) { next.focus(); break; }
        }
      }
    };
  });
}
function renderEfforts() {
  const box = $('effort-options'); box.replaceChildren();
  const options = selectedModel()?.reasoning?.options || [];
  for (const option of options) {
    const button = document.createElement('button'); button.className = 'model-option';
    button.setAttribute('role', 'menuitemradio'); button.effortValue = option.value;
    button.setAttribute('aria-checked', String(option.value === runtimeInfo.reasoning_effort));
    const label = document.createElement('span'); label.className = 'model-copy'; label.textContent = option.label;
    const check = document.createElement('span'); check.className = 'model-check'; check.setAttribute('aria-hidden', 'true');
    check.textContent = option.value === runtimeInfo.reasoning_effort ? '✓' : '';
    button.append(label, check); button.onclick = () => changeEffort(option.value); box.append(button);
  }
  $('effort-status').textContent = options.length ? 'Applies to subsequent messages in this app session.' :
    'Select a model to see its supported options.';
  wireModelOptionKeys([...box.children], closeEffortMenu);
}
function openEffortMenu(focus = false) {
  if (composerLocked() || !(selectedModel()?.reasoning?.options.length)) return;
  closeComposerMenu(); closeSlashMenu(); closeModelMenu();
  renderEfforts(); $('effort-menu').hidden = false; $('effort-trigger').setAttribute('aria-expanded', 'true');
  if (focus) ([...$('effort-options').children].find(button => button.effortValue === runtimeInfo.reasoning_effort) ||
    $('effort-options').children[0]).focus();
}
async function changeEffort(effort) {
  if (composerLocked() || !selectedModel()?.reasoning?.options.some(option => option.value === effort)) return;
  changingEffort = true; closeEffortMenu(); setBusy(false);
  try {
    const response = await fetch('/effort', {method: 'POST', headers: {'Content-Type': 'application/json'},
      body: JSON.stringify({effort})});
    const result = await response.json(); if (!response.ok) throw Error(result.error);
    runtimeInfo.reasoning_effort = result.reasoning_effort;
    status('Reasoning effort updated for subsequent messages.');
  } catch (error) { status('Cannot change reasoning effort: ' + error.message); }
  finally {
    changingEffort = false; await refreshRuntime(); renderEfforts(); setBusy(false); $('effort-trigger').focus(); maybeReload();
  }
}
async function fetchModels() {
  if (fetchingModels || modelSettingsBusy()) return;
  fetchingModels = true; $('models-refresh').disabled = true;
  $('models-status').textContent = 'Checking LM Studio…';
  try {
    const response = await fetch('/models'), result = await response.json();
    if (!response.ok) throw Error(result.error);
    modelInventory = {...result, models: result.models.filter(model =>
      model.quantization === 'Q4' || model.quantization?.startsWith('Q4_'))}; renderModels();
    $('models-status').textContent = modelInventory.models.length ?
      (result.context_tokens / 1024) + 'K context · Loading may take a minute.' : 'No downloaded Q4 language models found on this server.';
  } catch (error) {
    modelInventory = null; renderModels();
    $('models-status').textContent = 'Cannot list models: ' + error.message;
  } finally { fetchingModels = false; lockModelControls(); }
}
async function openModelMenu(focus = false) {
  if (composerLocked()) return;
  closeEffortMenu(); closeComposerMenu(); closeSlashMenu();
  $('model-menu').hidden = false; $('composer-model').setAttribute('aria-expanded', 'true');
  await fetchModels();
  if (focus && !$('model-menu').hidden) {
    ([...$('model-options').children].find(button => button.modelSelected && !button.disabled) ||
      [...$('model-options').children].find(button => !button.disabled) || $('models-refresh')).focus();
  }
}
async function changeModel(key) {
  if (composerLocked() || !modelInventory?.models.some(model => model.key === key && model.available)) return;
  changingModel = true; closeModelMenu(); setBusy(false);
  status('Loading the selected model. Your conversation and draft are preserved.');
  try {
    const response = await fetch('/model', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({key})});
    const result = await response.json(); if (!response.ok) throw Error(result.error);
    runtimeInfo.model = result.model;
    runtimeInfo.reasoning_effort = result.reasoning_effort;
    status('Model switched for this app session. Continue in the same conversation.');
  } catch (error) { status('Cannot switch models: ' + error.message); }
  finally {
    changingModel = false; modelInventory = null;
    await refreshRuntime(); await fetchModels(); setBusy(false); $('prompt').focus(); maybeReload();
  }
}
$('composer-model').onclick = () => $('model-menu').hidden ? openModelMenu() : closeModelMenu();
$('composer-model').onkeydown = event => {
  if (event.key === 'ArrowDown') { event.preventDefault(); openModelMenu(true); }
};
$('models-refresh').onclick = fetchModels;
$('effort-trigger').onclick = () => $('effort-menu').hidden ? openEffortMenu() : closeEffortMenu();
$('effort-trigger').onkeydown = event => {
  if (event.key === 'ArrowDown') { event.preventDefault(); openEffortMenu(true); }
};
$('model-control').addEventListener('focusout', event => {
  if (event.relatedTarget && !$('model-control').contains(event.relatedTarget)) closeModelMenu();
});
$('effort-control').addEventListener('focusout', event => {
  if (event.relatedTarget && !$('effort-control').contains(event.relatedTarget)) closeEffortMenu();
});
window.addEventListener('click', event => { if (!$('model-control').contains(event.target)) closeModelMenu(); });
window.addEventListener('click', event => { if (!$('effort-control').contains(event.target)) closeEffortMenu(); });
window.addEventListener('keydown', event => {
  if (event.key === 'Escape' && !$('model-menu').hidden) { event.preventDefault(); closeModelMenu(true); }
  if (event.key === 'Escape' && !$('effort-menu').hidden) { event.preventDefault(); closeEffortMenu(true); }
});
