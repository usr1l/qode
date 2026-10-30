// Local composer actions share the existing handlers. Slash text never grants access.
const composerCommands = [
  {name: 'attach', description: 'Choose an image', run: () => $('file').click()},
  {name: 'permissions', description: 'Choose the access level', run: () => openComposerMenu(true)},
  {name: 'new', description: 'Start a new chat and keep the current draft', run: () => $('clear').click()},
  {name: 'settings', description: 'Open Settings', run: () => showWorkspaceTab('settings', true)},
  {name: 'export', description: 'Download this conversation as JSON', run: () => $('export').click()},
  {name: 'help', description: 'Show available commands', run: () => status('Commands: ' + composerCommands.map(item => '/' + item.name).join(', ') + '. Type / to choose a command.')},
  {name: 'workspace', description: 'Choose a folder for this conversation', run: () => openWorkspacePicker()},
];
let slashMatches = [], slashIndex = 0, slashOpen = false, slashFromTyping = false, dismissedSlash = null;
let composerMenuReturn = 'composer-menu-toggle';

function composerLocked() {
  return busy || runtimeInfo.busy || loadingThread || changingPermissions || workspaceChanging || modelSettingsBusy();
}
function resizeComposerPrompt() {
  const prompt = $('prompt');
  prompt.style.height = 'auto';
  prompt.style.height = Math.max(44, Math.min(prompt.scrollHeight || 44, 220)) + 'px';
}
function closeComposerMenu(focus = false) {
  $('composer-menu').hidden = true;
  $('composer-menu-toggle').setAttribute('aria-expanded', 'false');
  $('permission-trigger').setAttribute('aria-expanded', 'false');
  if (focus) $(composerMenuReturn).focus();
}
function showComposerPermissions(open, focus = false) {
  if (open && permissionUnavailable) return;
  $('composer-menu-main').hidden = open;
  $('composer-permission-panel').hidden = !open;
  $('permission-trigger').setAttribute('aria-expanded', String(open));
  if (focus) {
    if (open) (permissionButtons.find(button => button.permissionMode === permissionMode) || permissionButtons[0]).focus();
    else $('composer-permissions').focus();
  }
}
function openComposerMenu(permissions = false) {
  if (composerLocked() || (permissions && permissionUnavailable)) return;
  composerMenuReturn = permissions ? 'permission-trigger' : 'composer-menu-toggle';
  closeEffortMenu(); closeModelMenu(); closeSlashMenu(); showComposerPermissions(permissions);
  $('composer-menu').hidden = false;
  $('composer-menu-toggle').setAttribute('aria-expanded', 'true');
  if (permissions) showComposerPermissions(true, true);
}
function lockComposerControls() {
  const locked = !!composerLocked();
  for (const id of ['composer-menu-toggle', 'composer-attach', 'composer-commands', 'settings-tab', 'export']) $(id).disabled = locked;
  $('composer-permissions').disabled = locked || permissionUnavailable;
  $('permission-trigger').disabled = locked || permissionUnavailable;
  if (locked) { closeComposerMenu(); closeSlashMenu(); }
  lockModelControls();
  lockWorkspaceControls();
  resizeComposerPrompt();
}
function closeSlashMenu() {
  slashOpen = false; $('slash-menu').hidden = true;
  $('prompt').removeAttribute('aria-activedescendant');
}
function renderSlashMenu() {
  const box = $('slash-options'); box.replaceChildren();
  $('slash-empty').hidden = slashMatches.length !== 0;
  slashMatches.forEach((command, index) => {
    const button = document.createElement('button'); button.className = 'slash-option';
    button.id = 'slash-option-' + index; button.tabIndex = -1; button.setAttribute('role', 'option');
    button.setAttribute('aria-selected', String(index === slashIndex));
    const title = document.createElement('span'); title.className = 'slash-name'; title.textContent = '/' + command.name;
    const description = document.createElement('span'); description.className = 'slash-description'; description.textContent = command.description;
    button.append(title, description); button.disabled = command.name === 'permissions' && permissionUnavailable;
    button.onmousedown = event => event.preventDefault();
    button.onclick = event => { event?.stopPropagation(); runComposerCommand(command, slashFromTyping); }; box.append(button);
  });
  if (slashMatches.length) $('prompt').setAttribute('aria-activedescendant', 'slash-option-' + slashIndex);
  else $('prompt').removeAttribute('aria-activedescendant');
}
function openSlashMenu(fromTyping = false, query = '') {
  if (composerLocked()) return;
  closeEffortMenu(); closeModelMenu(); closeComposerMenu(); slashFromTyping = fromTyping;
  slashMatches = composerCommands.filter(command => command.name.startsWith(query.toLowerCase()));
  slashIndex = 0; slashOpen = true; $('slash-menu').hidden = false; renderSlashMenu();
}
function updateSlashMenu() {
  const text = $('prompt').value;
  const match = /^\/([a-z-]*)$/i.exec(text);
  if (composerLocked() || !match || text === dismissedSlash) return closeSlashMenu();
  openSlashMenu(true, match[1]);
}
function runComposerCommand(command, consumeSlash = false) {
  if (composerLocked()) return;
  if (command.name === 'permissions' && permissionUnavailable) return status('Permissions are unavailable. Reconnect and try again.');
  if (consumeSlash) { $('prompt').value = ''; resizeComposerPrompt(); saveDraft(); }
  closeSlashMenu(); closeComposerMenu(); $('prompt').focus(); command.run();
}
function runSlashSubmission() {
  const match = /^\/([a-z-]*)$/i.exec($('prompt').value);
  if (!match) return false;
  if (composerLocked()) return true;
  const command = composerCommands.find(item => item.name === match[1].toLowerCase());
  if (command) runComposerCommand(command, true);
  else {
    openSlashMenu(true, match[1]);
    status(match[1] ? 'Unknown command /' + match[1] + '. Type /help for available commands.' : 'Choose a command with the arrow keys and Enter.');
  }
  return true;
}
function handleComposerKey(event) {
  if (event.isComposing) return true;
  if (event.key === 'Escape') {
    if (slashOpen) { dismissedSlash = $('prompt').value; closeSlashMenu(); event.preventDefault(); return true; }
    if (!$('composer-menu').hidden) { closeComposerMenu(true); event.preventDefault(); return true; }
  }
  if (!slashOpen || event.shiftKey || event.altKey) return false;
  if (event.key === 'ArrowDown' || event.key === 'ArrowUp') {
    event.preventDefault();
    if (slashMatches.length) slashIndex = (slashIndex + (event.key === 'ArrowDown' ? 1 : slashMatches.length - 1)) % slashMatches.length;
    renderSlashMenu(); $('slash-options').children[slashIndex]?.scrollIntoView?.({block: 'nearest'}); return true;
  }
  if (event.key === 'Enter') {
    event.preventDefault();
    if (slashMatches.length) runComposerCommand(slashMatches[slashIndex], slashFromTyping);
    else status('No matching command. Press Esc to keep editing.');
    return true;
  }
  return false;
}
$('composer-menu-toggle').onclick = () => $('composer-menu').hidden ? openComposerMenu() : closeComposerMenu();
$('permission-trigger').onclick = () => !$('composer-menu').hidden && !$('composer-permission-panel').hidden ? closeComposerMenu() : openComposerMenu(true);
$('composer-menu-toggle').onkeydown = event => {
  if (event.key === 'ArrowDown') { event.preventDefault(); openComposerMenu(); $('composer-attach').focus(); }
};
$('permission-trigger').onkeydown = event => {
  if (event.key === 'ArrowDown') { event.preventDefault(); openComposerMenu(true); }
};
$('composer-attach').onclick = () => runComposerCommand(composerCommands[0]);
$('composer-permissions').onclick = () => { if (!composerLocked()) showComposerPermissions(true, true); };
$('composer-menu-back').onclick = () => showComposerPermissions(false, true);
$('composer-commands').onclick = () => { openSlashMenu(); $('prompt').focus(); };
const exportChat = $('export').onclick;
$('export').onclick = () => { if (!composerLocked()) { closeComposerMenu(); exportChat(); } };
const menuItems = ['composer-attach', 'composer-workspace', 'composer-permissions', 'composer-commands', 'settings-tab', 'export'];
menuItems.forEach((id, index) => {
  $(id).onkeydown = event => {
    if (event.key === 'Escape') closeComposerMenu(true);
    if (event.key === 'ArrowDown' || event.key === 'ArrowUp') {
      event.preventDefault(); const direction = event.key === 'ArrowDown' ? 1 : -1;
      for (let step = 1; step <= menuItems.length; step++) {
        const next = $(menuItems[(index + direction * step + menuItems.length) % menuItems.length]);
        if (!next.disabled) { next.focus(); break; }
      }
    }
  };
});
$('prompt').addEventListener('input', updateSlashMenu);
$('prompt').addEventListener('input', resizeComposerPrompt);
$('prompt').addEventListener('blur', closeSlashMenu);
$('composer-actions').addEventListener('focusout', event => {
  if (event.relatedTarget && !$('composer-actions').contains(event.relatedTarget)) closeComposerMenu();
});
window.addEventListener('click', event => {
  if (!$('composer-actions').contains(event.target)) closeComposerMenu();
  if (!$('slash-menu').contains(event.target) && event.target !== $('prompt') && !$('composer-commands').contains(event.target)) closeSlashMenu();
});
window.addEventListener('keydown', event => {
  if (event.key === 'Escape' && !$('composer-menu').hidden) closeComposerMenu(true);
});
