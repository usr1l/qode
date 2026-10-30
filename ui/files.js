// Server-owned bindings and source previews; no document inference from browsing.
let taskWorkspace = {path: null, label: 'Choose workspace'}, workspaceChanging = false;
let workspaceEpoch = 0, pickerEpoch = 0, previewEpoch = 0, pickerPath = null, activitySignature = '';
let workspaceOCRActive = false, workspaceOCRSubmitted = false;
async function workspacePost(action, body, requestId) {
  const response = await fetch('/workspace/' + action, {method: 'POST', headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({...body, request_id: requestId})});
  const result = await response.json();
  if (!response.ok) throw Error(result.error);
  if (result.request_id !== requestId) throw Error('Workspace response identity did not match.');
  return result;
}
function setTaskWorkspace(value) {
  taskWorkspace = value?.path && typeof value.path === 'string' ? value : {path: null, label: 'Choose workspace'};
  $('workspace-chip').textContent = taskWorkspace.label || taskWorkspace.path;
  $('workspace-chip').title = taskWorkspace.path || 'Choose workspace';
  $('thread-workspace-path').textContent = taskWorkspace.path || 'Choose workspace';
}
function lockWorkspaceControls() {
  const locked = busy || runtimeInfo.busy || loadingThread || workspaceChanging || modelSettingsBusy();
  for (const id of ['workspace-chip', 'composer-workspace', 'thread-workspace', 'workspace-path',
    'workspace-go', 'workspace-select', 'workspace-more']) $(id).disabled = locked;
  if ((busy || runtimeInfo.busy) && !$('workspace-picker').hidden) closeWorkspacePicker();
}
async function loadWorkspaceBinding() {
  const epoch = ++workspaceEpoch, selected = sessionId;
  try {
    const result = await workspacePost('current', {session_id: selected}, 'workspace-' + epoch);
    if (epoch === workspaceEpoch && selected === sessionId) setTaskWorkspace(result.workspace);
  } catch (error) { if (epoch === workspaceEpoch) status('Cannot read workspace: ' + error.message); }
}
function closeWorkspacePicker() { pickerEpoch++; $('workspace-picker').hidden = true; }
function invalidateWorkspaceViews() {
  workspaceEpoch++; closeWorkspacePicker(); previewEpoch++; $('source-preview').hidden = true;
}
async function browseWorkspace(path, offset = 0) {
  if (composerLocked()) return;
  const epoch = ++pickerEpoch, selected = sessionId, id = 'workspace-' + (++workspaceEpoch);
  $('workspace-picker-message').textContent = 'Opening directory...';
  try {
    const result = await workspacePost('browse', {path: path || undefined, offset}, id);
    if (epoch !== pickerEpoch || selected !== sessionId || $('workspace-picker').hidden || composerLocked()) return;
    pickerPath = result.path; $('workspace-path').value = result.path;
    for (const [target, values] of [['workspace-locations', result.locations], ['workspace-breadcrumbs', result.breadcrumbs]]) {
      $(target).replaceChildren();
      for (const value of values) {
        const button = document.createElement('button'); button.className = 'secondary';
        button.textContent = value.label; button.title = value.path;
        button.onclick = () => browseWorkspace(value.path); $(target).append(button);
      }
    }
    if (!offset) $('workspace-directories').replaceChildren();
    for (const directory of result.directories) {
      const button = document.createElement('button'); button.className = 'workspace-directory secondary';
      button.textContent = directory.name + (directory.symlink ? ' (link)' : ''); button.title = directory.path;
      button.onclick = () => browseWorkspace(directory.path); $('workspace-directories').append(button);
    }
    $('workspace-more').hidden = result.next_offset == null;
    $('workspace-more').onclick = () => browseWorkspace(result.path, result.next_offset);
    $('workspace-picker-message').textContent = (result.failures || []).map(f => f.path + ': ' + f.error).join('\n')
      || 'Selecting a folder does not scan or upload its contents.';
  } catch (error) { if (epoch === pickerEpoch) $('workspace-picker-message').textContent = error.message; }
}
function openWorkspacePicker() {
  if (composerLocked()) return;
  closeComposerMenu(); closeSlashMenu(); saveDraft(); $('workspace-picker').hidden = false;
  pickerPath = null; browseWorkspace(taskWorkspace.path); $('workspace-path').focus();
}
async function selectWorkspace() {
  if (composerLocked() || !pickerPath) return;
  const path = $('workspace-path').value.trim() || pickerPath, selected = sessionId;
  const epoch = ++pickerEpoch, id = 'workspace-' + (++workspaceEpoch);
  workspaceChanging = true; setBusy(busy);
  try {
    const result = await workspacePost('select', {path, session_id: selected}, id);
    if (id !== 'workspace-' + workspaceEpoch || selected !== sessionId) return;
    setTaskWorkspace(result.workspace); closeWorkspacePicker(); status('Workspace selected.');
  } catch (error) { if (epoch === pickerEpoch) $('workspace-picker-message').textContent = 'Cannot save workspace: ' + error.message; }
  finally { workspaceChanging = false; setBusy(busy); }
}
function renderFileActivity(jobs) {
  jobs = (jobs || []).filter(job => job.session_id === undefined || job.session_id === sessionId);
  const signature = JSON.stringify(jobs);
  if (signature === activitySignature) return;
  activitySignature = signature;
  const box = $('file-activity'), opened = new Set([...box.children].filter(c => c.open).map(c => c.activityHandle));
  box.replaceChildren();
  for (const job of jobs || []) {
    const details = document.createElement('details'), summary = document.createElement('summary');
    details.className = 'file-activity'; details.activityHandle = job.handle; details.open = opened.has(job.handle);
    const editStatus = {inProgress: 'In progress', completed: 'Completed', failed: 'Failed', declined: 'Denied'};
    summary.textContent = job.tool === 'apply_patch' ? 'File changes: ' + (editStatus[job.status] || job.status) : job.tool + ': ' + job.status;
    details.append(summary);
    const result = job.result || {}, metadata = document.createElement('pre');
    if (job.tool === 'apply_patch') {
      appendFileChanges(details, result.changes || []);
      if (job.error) { metadata.textContent = job.error; details.append(metadata); }
      box.append(details);
      continue;
    }
    metadata.textContent = [result.path, result.extraction, result.coverage,
      'Partial: ' + !!result.partial + '; truncated: ' + !!result.truncated,
      ...['continuation', 'ocr_continuation', 'embedded_images_unsearched', 'failures', 'ocr_failures', 'cache_failures', 'uncached_scans', 'unsearched']
        .filter(k => result[k] != null).map(k => k + ': ' + JSON.stringify(result[k])), job.error].filter(Boolean).join('\n');
    details.append(metadata);
    for (const record of [...(result.records || []), ...(result.matches || [])]) {
      const button = document.createElement('button'), text = document.createElement('pre');
      const path = record.path || result.path, locator = record.locator || {};
      button.className = 'source-link secondary';
      button.textContent = path + ' ' + JSON.stringify(locator) + ' (' + record.method + (record.partial ? '; partial' : '') + ')';
      button.onclick = () => previewSource(path, locator, result.fingerprint);
      text.textContent = record.text || ''; details.append(button, text);
    }
    for (const page of result.visual_pages || []) {
      const button = document.createElement('button'); button.textContent = 'OCR page ' + page;
      button.onclick = () => requestPageOCR(result.path, page); details.append(button);
    }
    box.append(details);
  }
}
function appendFileChanges(container, changes) {
  if (!Array.isArray(changes)) return;
  for (const change of changes) {
    if (!change || typeof change.path !== 'string') continue;
    const details = document.createElement('details'), summary = document.createElement('summary');
    const kind = typeof change.kind === 'string' ? change.kind : change.kind?.type;
    details.className = 'file-change'; details.open = true;
    summary.textContent = ({add: 'Add', update: 'Update', delete: 'Delete'}[kind] || 'Change') + ': ' + change.path;
    details.append(summary);
    if (typeof change.kind?.move_path === 'string') {
      const destination = document.createElement('p'); destination.textContent = 'Move to: ' + change.kind.move_path;
      details.append(destination);
    }
    const diff = document.createElement('pre'); diff.className = 'file-change-diff';
    diff.textContent = typeof change.diff === 'string' ? change.diff : 'No textual diff was provided.';
    details.append(diff); container.append(details);
  }
}
async function requestPageOCR(path, page) {
  if (composerLocked()) return;
  saveDraft(); workspaceOCRActive = true; workspaceOCRSubmitted = false; setBusy(true);
  try {
    await workspacePost('ocr', {path, page, session_id: sessionId}, 'workspace-' + (++workspaceEpoch));
    workspaceOCRSubmitted = true;
    status('Reading this page with the selected model. Stop cancels OCR.');
    await refreshRuntime();
  } catch (error) { workspaceOCRActive = false; setBusy(false); status('Cannot start OCR: ' + error.message); }
}
function updateWorkspaceOCR(info) {
  if (workspaceOCRActive && workspaceOCRSubmitted && !info.busy) {
    workspaceOCRActive = false; setBusy(false);
    status('OCR job finished. Expand read activity for coverage and failures.');
  }
}
async function previewSource(path, locator, fingerprint) {
  if (composerLocked()) return;
  const epoch = ++previewEpoch, selected = sessionId, id = 'workspace-' + (++workspaceEpoch);
  saveDraft(); setBusy(true);
  $('source-preview').hidden = false; $('source-preview-text').textContent = 'Opening source...'; $('source-preview-image').hidden = true;
  try {
    const result = await workspacePost('preview', {path, locator, fingerprint}, id);
    if (epoch !== previewEpoch || selected !== sessionId) return;
    $('source-preview-title').textContent = result.path + ' ' + JSON.stringify(locator);
    $('source-preview-text').textContent = [result.extraction, result.coverage, 'Partial: ' + !!result.partial,
      'Continue: ' + JSON.stringify(result.continuation), ...(result.records || []).map(r => JSON.stringify(r.locator) + ' ' + r.text),
      ...(result.failures || [])].join('\n');
    if (result.image?.startsWith('data:image/png;base64,')) {
      $('source-preview-image').src = result.image; $('source-preview-image').hidden = false;
    }
  } catch (error) { if (epoch === previewEpoch) $('source-preview-text').textContent = error.message; }
  finally { setBusy(false); }
}
$('composer-workspace').onclick = $('workspace-chip').onclick = $('thread-workspace').onclick = openWorkspacePicker;
$('workspace-close').onclick = closeWorkspacePicker; $('workspace-select').onclick = selectWorkspace;
$('workspace-go').onclick = () => browseWorkspace($('workspace-path').value.trim());
$('workspace-path').onkeydown = event => { if (event.key === 'Enter') { event.preventDefault(); $('workspace-go').click(); } };
$('source-preview-close').onclick = () => { previewEpoch++; $('source-preview').hidden = true; };
window.addEventListener('keydown', event => {
  if (event.key === 'Escape') { closeWorkspacePicker(); previewEpoch++; $('source-preview').hidden = true; }
});
