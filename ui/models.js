// Show Q4 variants in this picker; the backend remains model-agnostic.
let changingModel = false, fetchingModels = false, modelInventory = null;

function closeModelMenu(focus = false) {
  $('model-menu').hidden = true;
  $('composer-model').setAttribute('aria-expanded', 'false');
  if (focus) $('composer-model').focus();
}
function updateModelLabel() {
  const selected = modelInventory?.selected === runtimeInfo.model ? modelInventory.models.find(model => model.selected) : null;
  $('model-label').textContent = changingModel ? 'Loading model…' : selected ?
    selected.name + ' · ' + selected.quantization : runtimeInfo.model || 'Local model';
  $('composer-model').title = 'Choose a local Q4 model. Current instance: ' + (runtimeInfo.model || 'unavailable');
}
function lockModelControls() {
  const locked = !!composerLocked();
  $('composer-model').disabled = locked;
  $('models-refresh').disabled = locked || fetchingModels;
  for (const button of $('model-options').children) button.disabled = locked || !button.modelAvailable;
  if (locked) closeModelMenu();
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
  const buttons = [...box.children];
  buttons.forEach((button, index) => {
    button.onkeydown = event => {
      if (event.key === 'Escape') { event.preventDefault(); closeModelMenu(true); }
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
  lockModelControls();
}
async function fetchModels() {
  if (fetchingModels || changingModel) return;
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
  closeComposerMenu(); closeSlashMenu();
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
$('model-control').addEventListener('focusout', event => {
  if (event.relatedTarget && !$('model-control').contains(event.relatedTarget)) closeModelMenu();
});
window.addEventListener('click', event => { if (!$('model-control').contains(event.target)) closeModelMenu(); });
window.addEventListener('keydown', event => {
  if (event.key === 'Escape' && !$('model-menu').hidden) { event.preventDefault(); closeModelMenu(true); }
});
