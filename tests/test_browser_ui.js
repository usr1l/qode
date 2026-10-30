// Run shipped browser handlers against a minimal DOM and local HTTP fixtures.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

class Element {
  constructor() {
    this.value = ''; this.children = []; this.textContent = ''; this.attributes = {};
    this.listeners = {}; this.style = {};
    const names = new Set();
    this.classList = {contains: name => names.has(name), toggle: (name, on) => on ? names.add(name) : names.delete(name)};
  }
  append(...items) { this.children.push(...items); }
  replaceChildren(...items) { this.children = items; }
  addEventListener(name, handler) { (this.listeners[name] ||= []).push(handler); }
  dispatch(name, event = {}) { for (const handler of this.listeners[name] || []) handler(event); }
  setAttribute(name, value) { this.attributes[name] = value; }
  removeAttribute(name) { delete this.attributes[name]; }
  focus() { this.focusCount = (this.focusCount || 0) + 1; }
  click() { if (!this.disabled) { this.clickCount = (this.clickCount || 0) + 1; return this.onclick?.(); } }
  set innerHTML(_) { throw Error('HTML injection must not be used'); }
}

async function harness(storage = new Map()) {
  const elements = new Map();
  const html = fs.readFileSync(path.join(__dirname, '../ui/index.html'), 'utf8');
  const markup = new Map([...html.matchAll(/<[^>]*\bid="([^"]+)"[^>]*>/g)].map(match => [match[1], match[0]]));
  const get = id => {
    assert.ok(markup.has(id), 'Missing HTML element: ' + id);
    if (!elements.has(id)) { const element = new Element(); element.hidden = /\shidden[\s>]/.test(markup.get(id)); elements.set(id, element); }
    return elements.get(id);
  };
  const state = {calls: [], reloads: 0, revision: 'first', storage, permissionMode: 'full-access', approvals: [], downloads: [], model: 'fixture', effort: 'medium'};
  state.workspaces = {}; state.lastWorkspace = null;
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
    Blob,
    URL: {createObjectURL: blob => { state.downloads.push(blob); return 'blob:fixture'; }, revokeObjectURL() {}},
    setTimeout: handler => handler(),
    fetch: async (route, options) => {
      const body = options ? JSON.parse(options.body) : null;
      state.calls.push({route, body});
      if (route.startsWith('/workspace/')) {
        const workspace = path => ({path, label: path ? path.split('/').pop() : 'Choose workspace'});
        if (route === '/workspace/current') return reply({request_id: body.request_id,
          workspace: workspace(body.session_id ? state.workspaces[body.session_id] : state.lastWorkspace)});
        if (route === '/workspace/select') {
          if (state.failWorkspace) return reply({error: 'disk full'}, false);
          if (state.holdWorkspaceSave) await new Promise(resolve => { state.finishWorkspaceSave = resolve; });
          state.lastWorkspace = body.path; if (body.session_id) state.workspaces[body.session_id] = body.path;
          return reply({request_id: body.request_id, workspace: workspace(body.path)});
        }
        if (route === '/workspace/browse') {
          if (state.browseGates?.[body.path]) await state.browseGates[body.path];
          return reply({request_id: body.request_id, path: body.path || '/home/fixture', locations: [{label:'Ubuntu',path:'/home/fixture'}],
            breadcrumbs: [{label:'/',path:'/'}], directories:[{name:'<script>folder</script>',path:'/home/fixture/child'}], failures:[], next_offset:null});
        }
        if (route === '/workspace/preview') return reply({request_id:body.request_id,path:body.path,
          extraction:'native',coverage:'Preview only',records:[{locator:{line:2},text:'<script>document</script>'}],failures:[]});
      }
      if (route === '/status') return reply({ready: true, version: 'fixture', model: state.model, reasoning_effort: state.effort, network: {},
        permission_mode: state.permissionMode, approvals: state.approvals, model_operation: state.modelJob,
        file_activity: state.fileActivity || [],
        busy: ['preparing','unloading','loading','cancelling','verifying','unknown'].includes(state.modelJob?.phase),
        model_state: state.modelState});
      if (route === '/models') {
        if (state.failInventory) return reply({error: 'Local server unavailable'}, false);
        return reply({selected: state.model, context_tokens: 32768, models: [
          {key: 'q4-a', name: 'First Q4 model', quantization: 'Q4_K_M', size_bytes: 6e9, available: true,
            loaded: true, selected: state.model === 'fixture', reasoning: {default: 'medium', options:
              [{value: 'none', label: 'Off'}, {value: 'low', label: 'Low'}, {value: 'medium', label: 'Medium'}, {value: 'xhigh', label: 'Extra high'}]}},
          {key: 'q4-b', name: '<script>Second Q4 model</script>', quantization: 'Q4_K_M', size_bytes: 17e9,
            available: true, loaded: state.model === 'second-instance', selected: state.model === 'second-instance',
            reasoning: {default: 'medium', options: [{value: 'none', label: 'Off'}, {value: 'medium', label: 'On'}]}},
          {key: 'q4-small', name: 'Small context', quantization: 'Q4_K_M', available: false, loaded: false, selected: false},
          {key: 'q8-hidden', name: 'Hidden Q8 model', quantization: 'Q8_0', available: true, loaded: false, selected: false},
        ]});
      }
      if (route === '/model/preflight') {
        if (state.preflightGates?.[body.key]) await state.preflightGates[body.key];
        return reply({id:'assessment-'+body.key, key:body.key, target:body.key,
          previous_key:'q4-a', warnings:state.memoryWarning?['Insufficient estimated memory headroom']:[],
          estimate:{memory:{totalBytes:8e9,totalVramBytes:3e9,confidence:'high'}},host:{available_ram:12e9,gpus:[{available:5e9}]}});
      }
      if (route === '/model/cancel') { state.modelJob={...state.modelJob,phase:'cancelled',message:'Cancelled'}; return reply(state.modelJob); }
      if (route === '/model/reconcile') { if(body.confirm_stopped)state.modelJob.phase='cancelled'; return reply(state.modelJob); }
      if (route === '/model') {
        if (state.holdModel) await new Promise(resolve => { state.finishModel = resolve; });
        if (state.failModel) return reply({error: 'Fixture load failure'}, false);
        if (state.modelLoading) {
          state.modelJob={id:'active-'+body.key, key:body.key, phase:'loading', message:'Loading the selected model'};
          return reply(state.modelJob);
        }
        state.model = body.key === 'q4-b' ? 'second-instance' : 'fixture';
        if (state.model === 'second-instance' && !['none', 'medium'].includes(state.effort)) state.effort = 'medium';
        state.modelJob={id:'model-job', key:body.key, previous_key:'q4-a', phase:'succeeded', message:'Model loaded'};
        return reply(state.modelJob);
      }
      if (route === '/effort') {
        if (state.holdEffort) await new Promise(resolve => { state.finishEffort = resolve; });
        if (state.failEffort) return reply({error: 'Fixture effort failure'}, false);
        state.effort = body.effort; return reply({reasoning_effort: state.effort});
      }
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
        return chat ? reply({...chat, workspace: {path: state.workspaces[id] || null}, file_activity: state.savedActivity?.[id] || [], messages: [{role: 'user', text: 'Previous ' + id},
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
  for (const name of ['app.js', 'permissions.js', 'composer.js', 'models.js', 'model_loading.js', 'files.js', 'workspace.js']) {
    vm.runInContext(fs.readFileSync(path.join(__dirname, '../ui', name), 'utf8'), context);
  }
  await new Promise(setImmediate); // Drain startup fetch promises.
  return {...state, state, get, context, run: source => vm.runInContext(source, context)};
}

async function testModelSwitcher() {
  const {get, state, run} = await harness();
  get('prompt').value = 'Preserved draft';
  get('system').value = 'Preserved instructions';
  run("attachment='data:image/jpeg;base64,/9j/';");
  const previousHistory = run('JSON.stringify(history)');
  await get('composer-model').click();
  assert.equal(get('model-menu').hidden, false);
  assert.equal(get('model-options').children.length, 3);
  assert.equal(get('model-options').children[1].children[0].children[0].textContent, '<script>Second Q4 model</script>');
  assert.equal(get('model-options').children[2].disabled, true);
  get('model-options').children[0].onkeydown({key: 'ArrowDown', preventDefault() {}});
  assert.ok(get('model-options').children[1].focusCount);
  state.holdModel = true;
  const switching = get('model-options').children[1].click();
  await new Promise(setImmediate);
  assert.equal(get('send').disabled, true);
  assert.equal(get('composer-model').disabled, true);
  assert.equal(get('permission-trigger').disabled, true);
  assert.equal(get('clear').disabled, true);
  assert.equal(get('stop').hidden, true);
  assert.ok(get('threads').children.every(button => button.disabled));
  assert.match(get('model-label').textContent, /Loading model/);
  const before = state.calls.length;
  await run("changePermissions('read-only'); openThread('other-session');");
  await get('send').onclick();
  assert.equal(state.calls.length, before, 'No competing operations during model loading');
  await new Promise(setImmediate); state.finishModel(); await switching; await new Promise(setImmediate);
  assert.equal(run('runtimeInfo.model'), 'second-instance');
  assert.match(get('model-label').textContent, /Second Q4 model/);
  assert.equal(get('prompt').value, 'Preserved draft');
  assert.equal(get('system').value, 'Preserved instructions');
  assert.equal(get('session').value, 'saved-session');
  assert.equal(run('attachment'), 'data:image/jpeg;base64,/9j/');
  assert.equal(run('JSON.stringify(history)'), previousHistory);
  assert.equal(get('composer-model').disabled, false);
  state.holdModel = false; state.failModel = true;
  await get('composer-model').click();
  await get('model-options').children[0].click();
  assert.equal(run('runtimeInfo.model'), 'second-instance');
  assert.match(get('status').textContent, /Cannot change model/);
  state.failInventory = true;
  await get('composer-model').click();
  assert.equal(get('model-options').children.length, 0);
  assert.match(get('models-status').textContent, /Cannot list models/);
  get('composer-menu-toggle').click();
  assert.equal(get('model-menu').hidden, true);
}

async function testEffortSelector() {
  const {get, state, run} = await harness();
  assert.equal(get('effort-label').textContent, 'Medium');
  get('prompt').value = 'Keep draft during effort change';
  run("attachment='data:image/jpeg;base64,/9j/';");
  const previousHistory = run('JSON.stringify(history)');
  await get('effort-trigger').click();
  assert.equal(get('effort-menu').hidden, false);
  assert.equal(get('model-menu').hidden, true);
  assert.deepEqual(get('effort-options').children.map(button => button.children[0].textContent), ['Off', 'Low', 'Medium', 'Extra high']);
  state.holdEffort = true;
  const pending = get('effort-options').children[3].click();
  assert.equal(get('send').disabled, true);
  assert.equal(get('composer-model').disabled, true);
  assert.equal(get('clear').disabled, true);
  assert.equal(get('stop').hidden, true);
  state.finishEffort(); await pending;
  assert.equal(get('effort-label').textContent, 'Extra high');
  assert.equal(run('runtimeInfo.model'), 'fixture');
  assert.equal(get('prompt').value, 'Keep draft during effort change');
  assert.equal(run('JSON.stringify(history)'), previousHistory);
  assert.equal(run('attachment'), 'data:image/jpeg;base64,/9j/');
  assert.equal(get('session').value, 'saved-session');
  assert.equal(state.calls.filter(call => call.route === '/model' || call.route === '/chat').length, 0);
  state.holdEffort = false; state.failEffort = true;
  await get('effort-trigger').click(); await get('effort-options').children[1].click();
  assert.equal(get('effort-label').textContent, 'Extra high');
  assert.match(get('status').textContent, /Cannot change reasoning effort/);
  await get('composer-model').click(); await get('model-options').children[1].click(); await new Promise(setImmediate);
  assert.equal(get('effort-label').textContent, 'On');
  await get('effort-trigger').click();
  assert.deepEqual(get('effort-options').children.map(button => button.children[0].textContent), ['Off', 'On']);
  get('effort-options').children[0].onkeydown({key: 'Escape', preventDefault() {}});
  assert.equal(get('effort-menu').hidden, true);
}

async function testLoadingLifecycle() {
  const {get, state, run} = await harness();
  state.memoryWarning = true;
  get('prompt').value = 'Do not lose this draft';
  await get('composer-model').click(); await get('model-options').children[1].click();
  assert.equal(get('model-loading-title').textContent, 'Review memory estimate');
  assert.equal(state.calls.filter(call => call.route === '/model').length, 0);
  assert.equal(get('model-load-anyway').hidden, false);
  assert.equal(get('model-loading-warnings').children[0].textContent, 'Insufficient estimated memory headroom');
  await get('model-load-anyway').click(); await new Promise(setImmediate);
  assert.equal(state.calls.find(call => call.route === '/model').body.accept_warnings, true);
  assert.equal(get('prompt').value, 'Do not lose this draft');
  state.modelJob = {id: 'pending-job', key:'q4-a', phase:'loading', progress:.4, elapsed_seconds:2, message:'Loading'};
  await run('refreshRuntime()');
  assert.equal(get('model-load-cancel').disabled, false);
  assert.equal(get('model-loading-progress').value, .4);
  assert.equal(get('send').disabled, true);
  const modelCalls = state.calls.filter(call => call.route === '/model').length;
  await run('refreshRuntime()');
  assert.equal(state.calls.filter(call => call.route === '/model').length, modelCalls, 'Polling never restarts loads');
  await get('model-load-cancel').click();
  assert.equal(state.calls.filter(call => call.route === '/model/cancel').at(-1).body.id, 'pending-job');
  state.modelJob = {id:'unknown-job',key:'q4-a',phase:'unknown',message:'Outcome unknown'};
  await run('refreshRuntime()');
  assert.equal(get('model-load-refresh').hidden, false);
  assert.equal(get('model-load-retry').hidden, true);
  assert.equal(get('send').disabled, true);
  await get('model-load-confirm').click();
  assert.equal(state.calls.filter(call => call.route === '/model/reconcile').at(-1).body.confirm_stopped, true);
  state.modelState={connected:true,loaded:false,ready:false}; await run('refreshRuntime()');
  assert.equal(get('send').disabled, true, 'Runtime ready does not imply model ready');
}

async function testCancelledPreflightIsolation() {
  function deferred() {
    let resolve, reject;
    const promise = new Promise((yes, no) => { resolve = yes; reject = no; });
    return {promise, resolve, reject};
  }
  const success = await harness(), a = deferred(), b = deferred();
  success.state.preflightGates = {'q4-a': a.promise, 'q4-b': b.promise};
  const first = success.run("requestModelChange('q4-a')");
  success.get('model-load-cancel').click();
  const second = success.run("requestModelChange('q4-b')");
  a.resolve(); await first;
  assert.equal(success.run('changingModel'), true, 'Cancelled A must not release B preflight reservation');
  assert.equal(success.get('composer-model').disabled, true);
  assert.equal(success.get('send').disabled, true);
  assert.equal(success.run('currentModelOperation().key'), 'q4-b');
  b.resolve(); await second;
  assert.deepEqual(success.state.calls.filter(call => call.route === '/model').map(call => call.body.key), ['q4-b']);

  const failure = await harness(), stale = deferred();
  failure.state.preflightGates = {'q4-a': stale.promise};
  failure.state.modelLoading = true;
  const cancelled = failure.run("requestModelChange('q4-a')");
  failure.get('model-load-cancel').click();
  await failure.run("requestModelChange('q4-b')");
  stale.reject(Error('Delayed preflight failure')); await cancelled;
  await failure.run('refreshRuntime()');
  assert.equal(failure.get('model-loading-title').textContent, 'Loading model');
  assert.equal(failure.run('currentModelOperation().key'), 'q4-b');
  assert.equal(failure.get('model-load-cancel').hidden, false);
  assert.equal(failure.get('model-load-cancel').disabled, false);
  await failure.get('model-load-cancel').click();
  assert.equal(failure.state.calls.filter(call => call.route === '/model/cancel').at(-1).body.id, 'active-q4-b');
}

async function testWorkspaceFiles() {
  const {get, state, run} = await harness();
  assert.equal(get('workspace-chip').textContent, 'Choose workspace');
  get('prompt').value = 'Unsent draft'; get('system').value = 'Instructions';
  run("attachment='data:image/jpeg;base64,/9j/'; openWorkspacePicker()");
  await new Promise(setImmediate);
  assert.equal(get('workspace-picker').hidden, false);
  assert.equal(get('workspace-directories').children[0].textContent, '<script>folder</script>');
  get('workspace-path').value = '/home/fixture/project';
  state.failWorkspace = true;
  await get('workspace-select').click();
  assert.equal(get('workspace-chip').textContent, 'Choose workspace');
  assert.match(get('workspace-picker-message').textContent, /disk full/);
  state.failWorkspace = false;
  await get('workspace-select').click();
  assert.equal(get('workspace-chip').textContent, 'project');
  assert.equal(get('prompt').value, 'Unsent draft');
  assert.equal(run('attachment'), 'data:image/jpeg;base64,/9j/');
  assert.equal(get('system').value, 'Instructions');
  run('openWorkspacePicker()'); await new Promise(setImmediate);
  get('workspace-path').value = '/home/fixture/closed-while-saving';
  state.holdWorkspaceSave = true;
  const saving = get('workspace-select').click();
  get('workspace-close').click();
  state.finishWorkspaceSave(); await saving; state.holdWorkspaceSave = false;
  assert.equal(get('workspace-chip').textContent, 'closed-while-saving');
  get('clear').click(); await new Promise(setImmediate);
  assert.equal(get('workspace-chip').textContent, 'closed-while-saving');
  await run("openThread('other-session')");
  assert.equal(get('workspace-chip').textContent, 'Choose workspace');
  run('openWorkspacePicker()'); await new Promise(setImmediate);
  let release;
  state.browseGates = {'/old': new Promise(resolve => { release = resolve; })};
  const old = run("browseWorkspace('/old')");
  await run("browseWorkspace('/new')");
  assert.equal(get('workspace-path').value, '/new');
  release(); await old;
  assert.equal(get('workspace-path').value, '/new');
  run('setBusy(true)');
  assert.equal(get('workspace-picker').hidden, true);
  assert.equal(get('workspace-chip').disabled, true);
  const count = state.calls.length;
  run('openWorkspacePicker()');
  assert.equal(state.calls.length, count);
  run('setBusy(false)');
  run("renderFileActivity([{handle:'h',tool:'read_file',status:'completed',result:{path:'/fixture.txt',coverage:'Native only',records:[{text:'<script>unsafe</script>',locator:{line:2},method:'native'}],failures:[],partial:true}}])");
  const details = get('file-activity').children[0];
  assert.equal(details.children[3].textContent, '<script>unsafe</script>');
  await details.children[2].click();
  assert.equal(get('source-preview').hidden, false);
  assert.match(get('source-preview-text').textContent, /<script>document<\/script>/);
  assert.equal(state.calls.filter(c => c.route === '/chat').length, 0);
}

async function testNativeFileChanges() {
  const {get, state, run} = await harness();
  const changes = [
    {path: '/fixture/<img>.py', kind: {type: 'update', move_path: '/outside/<script>.py'}, diff: '-old\n+<script>untrusted diff</script>'},
    {path: '/fixture/new.txt', kind: {type: 'add'}, diff: '+new text'},
    {path: '/fixture/old.txt', kind: {type: 'delete'}, diff: '-old text'},
  ];
  get('prompt').value = 'Unsent edit follow-up'; get('system').value = 'Preserved instructions';
  run("attachment='data:image/jpeg;base64,/9j/'; setBusy(true)");
  state.fileActivity = [{handle: 'native-edit', tool: 'apply_patch', status: 'inProgress', result: {changes}}];
  await run('refreshRuntime()');
  let activity = get('file-activity').children[0];
  assert.equal(activity.children[0].textContent, 'File changes: In progress');
  assert.equal(activity.children[1].children[0].textContent, 'Update: /fixture/<img>.py');
  assert.equal(activity.children[1].children[1].textContent, 'Move to: /outside/<script>.py');
  assert.equal(activity.children[1].children[2].textContent, changes[0].diff);
  assert.equal(activity.children[2].children[0].textContent, 'Add: /fixture/new.txt');
  assert.equal(activity.children[3].children[0].textContent, 'Delete: /fixture/old.txt');
  assert.equal(get('workspace-chip').disabled, true);
  assert.ok(get('permission-options').children.every(button => button.disabled));
  assert.equal(get('prompt').value, 'Unsent edit follow-up');
  assert.equal(get('system').value, 'Preserved instructions');
  assert.equal(run('attachment'), 'data:image/jpeg;base64,/9j/');
  activity.open = true;
  for (const [status, label] of [['completed', 'Completed'], ['failed', 'Failed'], ['declined', 'Denied']]) {
    state.fileActivity[0].status = status; await run('refreshRuntime()');
    activity = get('file-activity').children[0];
    assert.equal(activity.children[0].textContent, 'File changes: ' + label);
    assert.equal(activity.open, true, 'Expanded edit activity survives status updates');
  }
  state.approvals = [{id: 'file-approval', kind: 'file', cwd: '/fixture', reason: 'Outside selected workspace',
    changes, decision: null, allowed_decisions: ['accept', 'decline', 'cancel']}];
  await run('refreshRuntime()');
  const approval = get('approvals').children[0];
  assert.equal(approval.children[0].textContent, 'Approve file changes?');
  assert.equal(approval.children[2].children[2].textContent, changes[0].diff);
  const actions = approval.children.find(child => child.className === 'approval-actions');
  assert.deepEqual(actions.children.map(button => button.textContent), ['Allow once', 'Deny', 'Cancel turn']);
  assert.equal(state.calls.filter(call => call.route === '/approval').length, 0, 'Displaying a proposal does not approve it');
  await actions.children[1].click();
  assert.deepEqual(state.calls.filter(call => call.route === '/approval').map(call => call.body), [{id: 'file-approval', decision: 'decline'}]);
  assert.equal(get('prompt').value, 'Unsent edit follow-up');
  state.approvals = []; run('setBusy(false)');
  state.savedActivity = {'other-session': [{...state.fileActivity[0], status: 'completed'}]};
  await run("openThread('other-session')");
  assert.equal(get('file-activity').children[0].children[0].textContent, 'File changes: Completed');
  assert.equal(get('file-activity').children[0].children[1].children[2].textContent, changes[0].diff);
  assert.match(get('permission-status').textContent, /Text\/code editing requires a workspace; command execution is disabled/);
  assert.match(get('permission-options').children[0].children[0].children[1].textContent, /wherever this OS account can write/);
  assert.match(get('permission-options').children[1].children[0].children[1].textContent, /selected workspace/);
  assert.match(get('permission-options').children[2].children[0].children[1].textContent, /ask before every/);
}

async function main() {
  await testNativeFileChanges();
  await testWorkspaceFiles();
  await testCancelledPreflightIsolation();
  await testLoadingLifecycle();
  await testEffortSelector();
  await testModelSwitcher();
  const app = await harness(), {get, state, run} = app;
  assert.equal(get('permission-label').textContent, 'Full access');
  assert.equal(get('model-label').textContent, 'First Q4 model · Q4_K_M');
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
  assert.equal(get('chat-tab').hidden, false);
  get('system').value = 'Instructions edited in Settings';
  get('chat-tab').onclick();
  assert.equal(get('settings-panel').hidden, true);
  assert.equal(get('chat-panel').hidden, false);
  assert.equal(get('prompt').value, 'Keep my draft while changing settings');
  assert.equal(get('system').value, 'Instructions edited in Settings');
  assert.equal(run('attachment'), 'data:image/jpeg;base64,/9j/');
  assert.equal(get('session').value, 'saved-session');
  assert.equal(state.calls.length, callsBeforeSettings, 'Tab switching must not fetch or submit anything');
  get('composer-menu-toggle').click(); get('settings-tab').click();
  assert.equal(get('settings-panel').hidden, false);
  assert.equal(get('chat-tab').hidden, false);
  assert.ok(get('settings-title').focusCount > 0);
  get('chat-tab').click();
  assert.equal(get('chat-panel').hidden, false);
  assert.equal(get('chat-tab').hidden, true);
  run('removeImage()');
  get('prompt').value = 'Long task';
  const pending = get('send').onclick();
  assert.equal(get('stop').disabled, false);
  assert.equal(get('stop').hidden, false); assert.equal(get('send').hidden, true);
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
  assert.equal(get('send').hidden, false); assert.equal(get('stop').hidden, true);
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

  const composer = await harness(), c = composer.get;
  const markup = fs.readFileSync(path.join(__dirname, '../ui/index.html'), 'utf8');
  assert.doesNotMatch(markup.match(/<header[\s\S]*?<\/header>/)[0], /id="(?:settings-tab|export)"/);
  const key = (name, extra = {}) => c('prompt').onkeydown({key: name, preventDefault() {}, ...extra});
  const type = text => { c('prompt').value = text; c('prompt').dispatch('input'); };
  c('prompt').value = 'Preserve this draft'; composer.run("attachment='data:image/jpeg;base64,/9j/';");
  c('composer-menu-toggle').click();
  assert.equal(c('composer-menu').hidden, false);
  c('composer-attach').click();
  assert.equal(c('file').clickCount, 1, 'The menu dispatches to the existing image picker');
  assert.equal(c('prompt').value, 'Preserve this draft');
  assert.equal(c('composer-menu').hidden, true);
  c('composer-menu-toggle').click(); c('composer-permissions').click();
  assert.equal(c('composer-permission-panel').hidden, false);
  await c('permission-options').children[2].click();
  assert.equal(c('permission-label').textContent, 'Read-only');
  assert.equal(c('settings-permission-options').children[2].attributes['aria-pressed'], 'true');
  assert.equal(c('composer-menu').hidden, true);
  c('permission-trigger').click();
  assert.equal(c('composer-permission-panel').hidden, false);
  assert.equal(c('permission-trigger').attributes['aria-expanded'], 'true');
  c('permission-trigger').click(); assert.equal(c('composer-menu').hidden, true);

  const permissionPosts = composer.state.calls.filter(call => call.route === '/permissions').length;
  type('/');
  assert.equal(c('slash-menu').hidden, false); assert.equal(c('slash-options').children.length, 7);
  key('ArrowDown'); assert.equal(c('prompt').attributes['aria-activedescendant'], 'slash-option-1');
  key('Enter');
  assert.equal(c('prompt').value, ''); assert.equal(c('composer-permission-panel').hidden, false);
  assert.equal(composer.state.calls.filter(call => call.route === '/permissions').length, permissionPosts,
    'The permissions command opens controls without granting access');
  type('/settings'); key('Enter', {isComposing: true});
  assert.equal(c('prompt').value, '/settings', 'IME composition must not execute commands');
  key('Enter'); assert.equal(c('settings-panel').hidden, false); assert.equal(c('prompt').value, '');
  assert.equal(composer.run('attachment'), 'data:image/jpeg;base64,/9j/');
  assert.equal(c('session').value, 'saved-session');
  composer.run("showWorkspaceTab('chat')");
  type('/attach'); key('Enter'); assert.equal(c('file').clickCount, 2);
  assert.equal(composer.run('attachment'), 'data:image/jpeg;base64,/9j/');
  type('/help'); await c('send').onclick(); assert.match(c('status').textContent, /\/permissions/);
  type('/export'); key('Enter'); assert.equal(composer.state.downloads.length, 1);
  const exported = JSON.parse(await composer.state.downloads[0].text());
  assert.equal(exported.session_id, 'saved-session');
  assert.ok(exported.messages.length > 0);
  c('composer-menu-toggle').click(); c('export').click();
  assert.equal(composer.state.downloads.length, 2); assert.equal(c('composer-menu').hidden, true);
  type('/unknown'); await c('send').onclick();
  assert.match(c('status').textContent, /Unknown command/); assert.equal(c('prompt').value, '/unknown');
  assert.equal(c('slash-empty').hidden, false);
  key('Escape'); assert.equal(c('slash-menu').hidden, true); assert.equal(c('prompt').value, '/unknown');
  for (const text of ['/usr/local/bin/qode', 'Explain /settings', '/settings\nExplain this command', '/settings\n', ' /settings']) {
    type(text); assert.equal(c('slash-menu').hidden, true);
    assert.equal(composer.run('runSlashSubmission()'), false);
    assert.equal(c('prompt').value, text);
  }
  type('Draft preserved through the command menu');
  c('composer-menu-toggle').click(); c('composer-commands').click();
  assert.equal(c('slash-menu').hidden, false);
  c('slash-options').children[2].click();
  assert.equal(c('session').value, '');
  assert.equal(composer.run("drafts.get('saved-session').prompt"), 'Draft preserved through the command menu');
  await composer.run("openThread('saved-session')");
  assert.equal(c('prompt').value, 'Draft preserved through the command menu');
  assert.equal(composer.run('attachment'), 'data:image/jpeg;base64,/9j/');
  type('/new'); key('Enter'); assert.equal(c('session').value, '');
  assert.equal(composer.state.calls.filter(call => call.route === '/chat').length, 0, 'Slash actions never submit model turns');
  type('/settings'); composer.run('setBusy(true)');
  assert.equal(c('composer-menu-toggle').disabled, true); assert.equal(c('slash-menu').hidden, true);
  await c('send').onclick(); assert.equal(c('prompt').value, '/settings');
  assert.equal(c('settings-panel').hidden, true);
  composer.run('setBusy(false)');
  assert.equal(composer.state.calls.filter(call => call.route === '/chat').length, 0);
  console.log('Browser checks passed: separate reasoning effort, model switching and Q4 filtering, unified composer menu, slash actions/filtering/keyboard navigation, permission synchronization, safe rendering, drafts, history, pagination, Stop/resume, and deferred reload.');
}
main().catch(error => { console.error(error); process.exitCode = 1; });
