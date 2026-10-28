// Permission state is authoritative on the local server, never in model content.
const permissionModes = [
  {id: 'full-access', label: 'Full access', description: 'Read, change files, and run commands without approval prompts.'},
  {id: 'default', label: 'Default permissions', description: 'Work in the sandbox; ask before exceeding its boundaries.'},
  {id: 'read-only', label: 'Read-only', description: 'Inspect files in the sandbox; ask before making changes.'},
];
let permissionMode = null, changingPermissions = false, permissionUnavailable = true;
let approvalSignature = '', approvalSubmitting = new Set();
const permissionButtons = [];

function lockPermissions() {
  const locked = busy || runtimeInfo.busy || loadingThread || changingPermissions || permissionUnavailable;
  for (const button of permissionButtons) button.disabled = locked;
  $('send').disabled = locked;
  $('permission-picker').setAttribute('aria-disabled', String(locked));
  if (locked) $('permission-picker').open = false;
}
$('permission-trigger').onclick = event => {
  if (busy || runtimeInfo.busy || loadingThread || changingPermissions || permissionUnavailable) event.preventDefault();
};
window.addEventListener('click', event => {
  if (!$('permission-picker').contains(event.target)) $('permission-picker').open = false;
});
function displayPermissions() {
  const current = permissionModes.find(mode => mode.id === permissionMode);
  $('permission-label').textContent = current?.label || 'Permissions unavailable';
  $('permission-trigger').setAttribute('aria-label', 'Permissions: ' + (current?.label || 'unavailable'));
  $('permission-status').textContent = current ? current.label + ' selected. Execution tools are not enabled yet.' :
    'Cannot verify permissions. Reconnect before changing the access level.';
  for (const button of permissionButtons) {
    button.setAttribute('aria-pressed', String(button.permissionMode === permissionMode));
    button.lastCheck.textContent = button.permissionMode === permissionMode ? '✓' : '';
  }
  lockPermissions();
}
async function changePermissions(mode) {
  if (busy || runtimeInfo.busy || loadingThread || changingPermissions || permissionUnavailable || mode === permissionMode) return;
  changingPermissions = true; lockPermissions();
  try {
    const response = await fetch('/permissions', {method: 'POST', headers: {'Content-Type': 'application/json'},
      body: JSON.stringify({mode})});
    const result = await response.json(); if (!response.ok) throw Error(result.error);
    if (!permissionModes.some(item => item.id === result.permission_mode)) throw Error('Invalid permission response.');
    permissionMode = result.permission_mode;
    status('Permissions updated for this application session.');
  } catch (error) { status('Cannot change permissions: ' + error.message); }
  finally {
    changingPermissions = false; displayPermissions(); $('permission-picker').open = false;
  }
}
for (const id of ['permission-options', 'settings-permission-options']) {
  const buttons = permissionModes.map(mode => {
    const button = document.createElement('button'); button.className = 'permission-option';
    button.permissionMode = mode.id; button.setAttribute('aria-pressed', 'false');
    const copy = document.createElement('span'), title = document.createElement('span'), description = document.createElement('span');
    copy.className = 'permission-copy'; title.className = 'permission-title'; title.textContent = mode.label;
    description.className = 'permission-description'; description.textContent = mode.description;
    copy.append(title, description);
    const check = document.createElement('span'); check.className = 'permission-check'; check.setAttribute('aria-hidden', 'true');
    button.lastCheck = check; button.append(copy, check); button.onclick = () => changePermissions(mode.id);
    button.disabled = true; $(id).append(button); permissionButtons.push(button); return button;
  });
  buttons.forEach((button, index) => {
    button.onkeydown = event => {
      const next = {ArrowDown: (index + 1) % buttons.length, ArrowUp: (index + buttons.length - 1) % buttons.length,
        Home: 0, End: buttons.length - 1}[event.key];
      if (next !== undefined) { event.preventDefault(); buttons[next].focus(); }
      if (event.key === 'Escape' && id === 'permission-options') {
        $('permission-picker').open = false; $('permission-trigger').focus();
      }
    };
  });
}
function updatePermissions(info) {
  const valid = permissionModes.some(mode => mode.id === info.permission_mode);
  permissionUnavailable = !valid;
  if (!changingPermissions && valid) permissionMode = info.permission_mode;
  if (!valid) permissionMode = null;
  displayPermissions();
  $('permission-workspace').textContent = info.workspace ? 'Current workspace: ' + info.workspace : '';
  renderApprovals(info.approvals || []);
}
async function decideApproval(id, decision) {
  if (approvalSubmitting.has(id)) return;
  approvalSubmitting.add(id); approvalSignature = '';
  renderApprovals(runtimeInfo.approvals || []);
  try {
    const response = await fetch('/approval', {method: 'POST', headers: {'Content-Type': 'application/json'},
      body: JSON.stringify({id, decision})});
    const result = await response.json(); if (!response.ok) throw Error(result.error);
    status(decision === 'accept' ? 'Approved once.' : decision === 'decline' ? 'Request denied.' : 'Cancellation requested.');
  } catch (error) { status('Cannot answer approval: ' + error.message); }
  finally { approvalSubmitting.delete(id); approvalSignature = ''; await refreshRuntime(); }
}
function renderApprovals(requests) {
  const signature = JSON.stringify(requests) + [...approvalSubmitting].join();
  if (signature === approvalSignature) return;
  approvalSignature = signature; const box = $('approvals'); box.replaceChildren();
  for (const request of requests) {
    const card = document.createElement('section'); card.className = 'approval-card';
    const title = document.createElement('h3'); title.textContent = request.kind === 'command' ? 'Approve command?' : 'Approve file changes?';
    const details = document.createElement('pre'); details.textContent = [request.command || request.path || 'File change approval',
      'Working directory: ' + request.cwd, request.reason,
      request.additional_permissions ? 'Requested permissions: ' + request.additional_permissions : ''].filter(Boolean).join('\n\n');
    card.append(title, details);
    if (request.decision) {
      const result = document.createElement('p'); result.textContent = {accept: 'Approved once', decline: 'Denied', cancel: 'Cancelled'}[request.decision];
      card.append(result);
    } else {
      const actions = document.createElement('div'); actions.className = 'approval-actions';
      for (const [decision, label] of [['accept', 'Allow once'], ['decline', 'Deny'], ['cancel', 'Cancel turn']]) {
        if (!request.allowed_decisions.includes(decision)) continue;
        const button = document.createElement('button'); button.textContent = label;
        button.disabled = approvalSubmitting.has(request.id); button.onclick = () => decideApproval(request.id, decision);
        actions.append(button);
      }
      card.append(actions);
    }
    box.append(card);
  }
}
