// Sidebar selection and unsent drafts. Codex remains the conversation store.
let threads = [], nextCursor = null, loadingThread = false, loadingList = false;
let pageRevision = null, reloadPending = false, checkingUpdates = false;
const drafts = new Map(), STORAGE_KEY = 'qode.workspace.v1';

function persistWorkspace() {
  try {
    localStorage.setItem(STORAGE_KEY, JSON.stringify({selected: sessionId,
      drafts: [...drafts].map(([id, draft]) => [id, {prompt: draft.prompt, instructions: draft.instructions}])}));
    return true;
  } catch (_) { return false; }
}
function saveDraft() {
  drafts.set(sessionId || 'new', {prompt: $('prompt').value, instructions: $('system').value, image: attachment});
  return persistWorkspace();
}
function restoreDraft() {
  const draft = drafts.get(sessionId || 'new');
  $('prompt').value = draft?.prompt || '';
  if (draft?.instructions !== undefined) $('system').value = draft.instructions;
  removeImage();
  if (draft?.image) { attachment = draft.image; $('preview').src = attachment; $('preview').hidden = false; }
  resizeComposerPrompt();
}
function restoreWorkspace() {
  try {
    const value = JSON.parse(localStorage.getItem(STORAGE_KEY));
    if (!value || !Array.isArray(value.drafts)) return null;
    for (const [id, draft] of value.drafts) {
      if (typeof id === 'string' && draft && typeof draft.prompt === 'string' && typeof draft.instructions === 'string') {
        drafts.set(id, {prompt: draft.prompt, instructions: draft.instructions});
      }
    }
    return {selected: typeof value.selected === 'string' ? value.selected : null};
  } catch (_) { return null; }
}
function showSidebar(open) {
  $('app-shell').classList.toggle('sidebar-open', open);
  $('toggle-threads').setAttribute('aria-expanded', String(open));
}
function showWorkspaceTab(name, focus = false) {
  closeEffortMenu(); closeModelMenu(); closeComposerMenu(); closeSlashMenu();
  for (const tab of ['chat', 'settings']) {
    const selected = tab === name;
    $(tab + '-panel').hidden = !selected;
  }
  $('chat-tab').hidden = name !== 'settings';
  if (name === 'chat') resizeComposerPrompt();
  if (focus) $(name === 'settings' ? 'settings-title' : 'prompt').focus();
}
$('chat-tab').onclick = () => showWorkspaceTab('chat', true);
$('settings-tab').onclick = () => showWorkspaceTab('settings', true);
function updateThreadControls() {
  $('threads-refresh').disabled = busy || runtimeInfo.busy || modelSettingsBusy() || workspaceChanging || loadingThread || loadingList;
  $('threads-more').disabled = busy || runtimeInfo.busy || modelSettingsBusy() || workspaceChanging || loadingThread || loadingList;
  renderThreads();
}
function renderThreads() {
  const box = $('threads'); box.replaceChildren();
  const visible = [...threads];
  if (!sessionId && history.length) visible.unshift({id: null, title: $('chat-title').textContent});
  for (const thread of visible) {
    const button = document.createElement('button'); button.className = 'thread';
    button.disabled = busy || runtimeInfo.busy || modelSettingsBusy() || workspaceChanging || loadingThread;
    button.setAttribute('aria-current', String(thread.id === sessionId)); button.title = thread.title;
    const title = document.createElement('span'); title.className = 'thread-title'; title.textContent = thread.title;
    const date = document.createElement('span'); date.className = 'thread-date';
    date.textContent = thread.updated_at ? new Date(thread.updated_at * 1000).toLocaleString([], {
      month: 'short', day: 'numeric', hour: '2-digit', minute: '2-digit'}) : 'New conversation';
    button.append(title, date); button.onclick = () => thread.id && openThread(thread.id); box.append(button);
  }
  $('threads-more').hidden = !nextCursor;
}
async function refreshThreads(append = false) {
  if (loadingList) return;
  loadingList = true; updateThreadControls();
  try {
    const response = await fetch('/threads' + (append && nextCursor ? '?cursor=' + encodeURIComponent(nextCursor) : ''));
    const result = await response.json(); if (!response.ok) throw Error(result.error);
    const combined = append ? [...threads, ...result.threads] : result.threads;
    const selected = threads.find(thread => thread.id === sessionId);
    threads = [...new Map(combined.map(thread => [thread.id, thread])).values()]; nextCursor = result.next_cursor;
    if (selected && !threads.some(thread => thread.id === sessionId)) threads.unshift(selected);
    $('threads-message').textContent = threads.length ? '' : 'Your chats will appear here.';
  } catch (error) { $('threads-message').textContent = 'Cannot load chats: ' + error.message; }
  finally { loadingList = false; updateThreadControls(); }
}
async function openThread(id, restoring = false) {
  if (busy || workspaceChanging || loadingThread || !restoring && (runtimeInfo.busy || modelSettingsBusy())) return;
  saveDraft(); loadingThread = true; setBusy(false); status('Opening conversation...');
  try {
    const response = await fetch('/thread?id=' + encodeURIComponent(id)), result = await response.json();
    if (!response.ok) throw Error(result.error);
    history = result.messages; useSession(result.id); setTaskWorkspace(result.workspace);
    renderFileActivity(result.file_activity || []); $('chat-title').textContent = result.title;
    if (!threads.some(thread => thread.id === result.id)) threads.unshift(result);
    restoreDraft(); persistWorkspace(); render(); showSidebar(false); showWorkspaceTab('chat'); status('Conversation opened.');
  } catch (error) { $('session').value = sessionId || ''; status('Cannot open conversation: ' + error.message); }
  finally { loadingThread = false; setBusy(false); maybeReload(); }
}
$('clear').onclick = () => {
  if (busy || runtimeInfo.busy || modelSettingsBusy() || workspaceChanging || loadingThread) return;
  saveDraft(); history = []; useSession(null); $('chat-title').textContent = 'New chat'; restoreDraft(); persistWorkspace();
  render(); renderThreads(); showSidebar(false); showWorkspaceTab('chat'); status('New conversation. Previous chats remain in the sidebar.'); $('prompt').focus();
  renderFileActivity([]); loadWorkspaceBinding();
};
$('resume').onclick = () => {
  const id = $('session').value.trim(); if (!id) return status('Enter a saved conversation ID.'); return openThread(id);
};
$('threads-refresh').onclick = () => refreshThreads();
$('threads-more').onclick = () => refreshThreads(true);
$('toggle-threads').onclick = () => showSidebar(!$('app-shell').classList.contains('sidebar-open'));
$('sidebar-close').onclick = $('sidebar-backdrop').onclick = () => showSidebar(false);
$('prompt').addEventListener('input', saveDraft);
$('system').addEventListener('input', saveDraft);
function maybeReload() {
  if (!reloadPending || busy || runtimeInfo.busy || modelSettingsBusy() || workspaceChanging || loadingThread) return;
  if (attachment) return status('Code updated. Send or remove the attached image, then refresh the page.');
  if (saveDraft()) location.reload();
  else status('Code updated. Copy your draft before refreshing; browser draft storage is unavailable.');
}
async function checkForUpdates() {
  if (checkingUpdates) return;
  checkingUpdates = true;
  try {
    const response = await fetch('/version'), result = await response.json();
    if (!response.ok || !result.reload_enabled) return;
    if (pageRevision && result.revision !== pageRevision) reloadPending = true;
    pageRevision = result.revision; maybeReload();
  } catch (_) { /* Preserve the page and drafts while the local server restarts. */ }
  finally { checkingUpdates = false; }
}
async function initialize() {
  const saved = restoreWorkspace();
  await refreshRuntime(); fetchModels(); await refreshThreads();
  if (saved?.selected) await openThread(saved.selected, !!runtimeInfo.model_operation && !runtimeInfo.turn_busy);
  else if (!saved && threads.length) await openThread(threads[0].id);
  else { restoreDraft(); render(); await loadWorkspaceBinding(); }
  await checkForUpdates();
}
window.addEventListener('beforeunload', saveDraft);
window.addEventListener('keydown', event => { if (event.key === 'Escape') showSidebar(false); });
initialize();
setInterval(() => { if (busy || runtimeInfo.model_operation && activeModelPhases.has(runtimeInfo.model_operation.phase)) refreshRuntime(); checkForUpdates(); }, 1500);
