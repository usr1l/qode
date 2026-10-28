// Run shipped browser handlers against a minimal DOM and local HTTP fixtures.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

class Element {
  constructor() {
    this.value = ''; this.children = []; this.textContent = ''; this.attributes = {};
    this.listeners = {};
    const names = new Set();
    this.classList = {contains: name => names.has(name), toggle: (name, on) => on ? names.add(name) : names.delete(name)};
  }
  append(...items) { this.children.push(...items); }
  replaceChildren(...items) { this.children = items; }
  addEventListener(name, handler) { this.listeners[name] = handler; }
  setAttribute(name, value) { this.attributes[name] = value; }
  removeAttribute(name) { delete this.attributes[name]; }
  focus() {}
  set innerHTML(_) { throw Error('HTML injection must not be used'); }
}

async function harness(storage = new Map()) {
  const elements = new Map();
  const get = id => {
    if (!elements.has(id)) elements.set(id, new Element());
    return elements.get(id);
  };
  const state = {calls: [], reloads: 0, revision: 'first', storage, permissionMode: 'full-access', approvals: []};
  const reply = (value, ok = true) => ({ok, json: async () => value});
  const chats = [
    {id: 'saved-session', title: '<script>untrusted title</script>', updated_at: 100},
    {id: 'other-session', title: 'Second conversation', updated_at: 50},
  ];
  const context = vm.createContext({
    document: {getElementById: get, createElement: () => new Element()},
    window: {addEventListener: () => {}},
    localStorage: {getItem: key => storage.get(key) || null, setItem: (key, value) => storage.set(key, value)},
    location: {reload: () => { state.reloads++; }},
    setInterval: () => {},
    fetch: async (route, options) => {
      const body = options ? JSON.parse(options.body) : null;
      state.calls.push({route, body});
      if (route === '/status') return reply({ready: true, version: 'fixture', model: 'fixture', network: {},
        permission_mode: state.permissionMode, approvals: state.approvals});
      if (route === '/permissions') {
        if (state.failPermissions) return reply({error: 'Fixture failure'}, false);
        state.permissionMode = body.mode; return reply({permission_mode: body.mode});
      }
      if (route === '/approval') {
        const request = state.approvals.find(item => item.id === body.id);
        request.decision = body.decision; return reply({resolved: true});
      }
      if (route === '/version') return reply({revision: state.revision, reload_enabled: true});
      if (route.startsWith('/threads')) return reply({threads: route.includes('?') ?
        [chats[1], {id: 'older-session', title: 'Older chat'}] : chats, next_cursor: route.includes('?') ? null : 'older'});
      if (route.startsWith('/thread?')) {
        const id = decodeURIComponent(route.split('=')[1]), chat = chats.find(item => item.id === id);
        return chat ? reply({...chat, messages: [{role: 'user', text: 'Previous ' + id},
          {role: 'assistant', text: '<script>untrusted reply</script>'}]}) : reply({error: 'Not found'}, false);
      }
      if (route === '/chat') {
        if (state.calls.filter(call => call.route === '/chat').length === 1) {
          return new Promise(resolve => { state.finishChat = resolve; });
        }
        return reply({session_id: body.session_id || 'new-session', text: 'Continued reply'});
      }
      if (route === '/cancel') {
        state.finishChat(reply({error: 'Chat interrupted.', interruption: 'native', session_id: 'saved-session',
          partial_text: '<script>untrusted partial text</script>'}, false));
        return reply({cancelled: true});
      }
      throw Error('Unexpected route ' + route);
    },
  });
  for (const name of ['app.js', 'permissions.js', 'workspace.js']) {
    vm.runInContext(fs.readFileSync(path.join(__dirname, '../ui', name), 'utf8'), context);
  }
  await new Promise(setImmediate); // Drain startup fetch promises.
  return {...state, state, get, context, run: source => vm.runInContext(source, context)};
}

async function main() {
  const app = await harness(), {get, state, run} = app;
  assert.equal(get('permission-label').textContent, 'Full access');
  assert.equal(get('permission-options').children[0].attributes['aria-pressed'], 'true');
  await get('settings-permission-options').children[2].onclick();
  assert.equal(get('permission-label').textContent, 'Read-only');
  assert.equal(get('permission-options').children[2].attributes['aria-pressed'], 'true');
  state.failPermissions = true;
  await get('permission-options').children[0].onclick();
  assert.equal(get('permission-label').textContent, 'Read-only', 'Failed changes preserve the effective mode');
  state.failPermissions = false;
  state.approvals = [{id: 'approval-fixture', kind: 'command', command: '<script>untrusted</script>', cwd: '/fixture',
    reason: 'Fixture reason', decision: null, allowed_decisions: ['accept', 'decline', 'cancel']}];
  await run('refreshRuntime()');
  const approvalCard = get('approvals').children[0];
  assert.match(approvalCard.children[1].textContent, /<script>untrusted<\/script>/);
  await approvalCard.children[2].children[0].onclick();
  assert.equal(state.calls.filter(call => call.route === '/approval').at(-1).body.decision, 'accept');
  state.approvals = []; await run('refreshRuntime()');
  assert.equal(get('threads').children.length, 2);
  assert.equal(get('threads').children[0].children[0].textContent, '<script>untrusted title</script>');
  assert.equal(get('session').value, 'saved-session');
  assert.equal(get('chat').children[1].children[1].textContent, '<script>untrusted reply</script>');
  get('prompt').value = 'Keep my draft while changing settings';
  run("attachment='data:image/jpeg;base64,/9j/';");
  const callsBeforeSettings = state.calls.length;
  get('settings-tab').onclick();
  assert.equal(get('chat-panel').hidden, true);
  assert.equal(get('settings-panel').hidden, false);
  assert.equal(get('settings-tab').attributes['aria-selected'], 'true');
  assert.equal(get('settings-tab').tabIndex, 0);
  assert.equal(get('chat-tab').tabIndex, -1);
  get('system').value = 'Instructions edited in Settings';
  get('chat-tab').onclick();
  assert.equal(get('settings-panel').hidden, true);
  assert.equal(get('chat-panel').hidden, false);
  assert.equal(get('prompt').value, 'Keep my draft while changing settings');
  assert.equal(get('system').value, 'Instructions edited in Settings');
  assert.equal(run('attachment'), 'data:image/jpeg;base64,/9j/');
  assert.equal(get('session').value, 'saved-session');
  assert.equal(state.calls.length, callsBeforeSettings, 'Tab switching must not fetch or submit anything');
  let prevented = false;
  get('chat-tab').onkeydown({key: 'ArrowRight', preventDefault: () => { prevented = true; }});
  assert.ok(prevented);
  assert.equal(get('settings-panel').hidden, false);
  get('settings-tab').onkeydown({key: 'Home', preventDefault() {}});
  assert.equal(get('chat-panel').hidden, false);
  run('removeImage()');
  get('prompt').value = 'Long task';
  const pending = get('send').onclick();
  assert.equal(get('stop').disabled, false);
  assert.ok(get('permission-options').children.every(button => button.disabled));
  const permissionCallCount = state.calls.filter(call => call.route === '/permissions').length;
  await get('permission-options').children[0].onclick();
  assert.equal(state.calls.filter(call => call.route === '/permissions').length, permissionCallCount);
  get('settings-tab').onclick();
  assert.equal(get('system').disabled, true, 'Settings remain locked during generation');
  get('chat-tab').onclick();
  assert.ok(get('threads').children.every(thread => thread.disabled));
  const callsBefore = state.calls.length;
  await run("openThread('other-session')");
  assert.equal(state.calls.length, callsBefore, 'Switching cannot replace an in-flight chat');
  await get('stop').onclick(); await pending;
  assert.equal(get('session').value, 'saved-session');
  assert.equal(get('send').disabled, false); assert.equal(get('stop').disabled, true);
  assert.match(get('status').textContent, /continue/);
  const partial = get('chat').children.at(-1);
  assert.equal(partial.children[0].textContent, 'Qode (interrupted)');
  assert.equal(partial.children[1].textContent, '<script>untrusted partial text</script>');
  get('prompt').value = 'continue'; await get('send').onclick();
  const turn = state.calls.filter(call => call.route === '/chat').at(-1);
  assert.equal(turn.body.session_id, 'saved-session'); assert.equal(turn.body.prompt, 'continue');
  assert.equal(turn.body.instructions, 'Instructions edited in Settings');
  assert.equal(get('chat').children.at(-1).children[1].textContent, 'Continued reply');

  get('prompt').value = 'Draft in first chat';
  get('settings-tab').onclick();
  await run("openThread('other-session')");
  assert.equal(get('chat-panel').hidden, false, 'Opening a conversation returns to Chat');
  assert.equal(get('session').value, 'other-session'); assert.equal(get('prompt').value, '');
  get('prompt').value = 'Draft in second chat';
  await run("openThread('saved-session')");
  assert.equal(get('prompt').value, 'Draft in first chat');
  await run("openThread('unknown-session')");
  assert.equal(get('session').value, 'saved-session'); assert.equal(get('prompt').value, 'Draft in first chat');
  assert.match(get('status').textContent, /Cannot open conversation/);
  await get('threads-more').onclick();
  assert.equal(get('threads').children.length, 3, 'Pagination deduplicates existing chats');
  get('settings-tab').onclick(); get('clear').onclick();
  assert.equal(get('chat-panel').hidden, false, 'New chat returns to Chat');
  assert.equal(get('session').value, ''); assert.equal(get('chat').children.length, 0);
  get('prompt').value = 'A new conversation'; await get('send').onclick();
  assert.equal(state.calls.filter(call => call.route === '/chat').at(-1).body.session_id, null);

  const hot = await harness();
  await hot.run("openThread('other-session')");
  hot.get('prompt').value = 'Keep this unsent draft';
  hot.state.revision = 'updated'; await hot.run('checkForUpdates()');
  assert.equal(hot.state.reloads, 1);
  const restored = await harness(hot.state.storage);
  assert.equal(restored.get('session').value, 'other-session');
  assert.equal(restored.get('prompt').value, 'Keep this unsent draft');

  const active = await harness(); active.get('prompt').value = 'Long running prompt';
  const activeTurn = active.get('send').onclick();
  active.state.revision = 'updated'; await active.run('checkForUpdates()');
  assert.equal(active.state.reloads, 0, 'Code changes must not refresh an active reply');
  await active.get('stop').onclick(); await activeTurn;
  assert.equal(active.state.reloads, 1, 'Reload occurs after native interruption completes');

  const image = await harness();
  image.run("attachment='data:image/jpeg;base64,/9j/';"); image.state.revision = 'updated';
  await image.run('checkForUpdates()');
  assert.equal(image.state.reloads, 0, 'An unsent image must not be discarded by hot reload');
  assert.match(image.get('status').textContent, /attached image/);
  console.log('Browser checks passed: settings tabs, keyboard navigation, draft preservation, native history, sidebar selection, pagination, Stop/resume, safe rendering, and deferred hot reload.');
}
main().catch(error => { console.error(error); process.exitCode = 1; });
