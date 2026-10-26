// Exercise the shipped event handlers without a browser or external packages.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

class Element {
  constructor() { this.value = ''; this.children = []; this.textContent = ''; }
  append(...items) { this.children.push(...items); }
  replaceChildren(...items) { this.children = items; }
  addEventListener() {}
  removeAttribute() {}
  focus() {}
  set innerHTML(_) { throw Error('HTML injection must not be used'); }
}

async function main() {
  const elements = new Map();
  const get = id => {
    if (!elements.has(id)) elements.set(id, new Element());
    return elements.get(id);
  };
  const calls = [];
  let finishChat;
  const reply = (value, ok = true) => ({ok, json: async () => value});
  const context = vm.createContext({
    document: {getElementById: get, createElement: () => new Element()},
    setInterval: () => {},
    fetch: async (route, options) => {
      if (route === '/status') return reply({ready: true, version: 'fixture', model: 'fixture', network: {}});
      calls.push({route, body: JSON.parse(options.body)});
      if (route === '/chat') {
        if (calls.filter(c => c.route === '/chat').length === 1) {
          return new Promise(resolve => { finishChat = resolve; });
        }
        return reply({session_id: 'saved-session', text: 'Continued reply'});
      }
      if (route === '/cancel') {
        finishChat(reply({error: 'Chat interrupted.', interruption: 'native', session_id: 'saved-session',
                          partial_text: '<script>untrusted partial text</script>'}, false));
        return reply({cancelled: true});
      }
      throw Error('Unexpected route ' + route);
    },
  });
  const source = fs.readFileSync(path.join(__dirname, '../flight_chat.py'), 'utf8');
  vm.runInContext(source.match(/<script>([\s\S]*?)<\/script>/)[1], context);
  get('prompt').value = 'Long task';
  const pending = get('send').onclick();
  assert.equal(get('stop').disabled, false);
  await get('stop').onclick();
  await pending;
  assert.equal(get('session').value, 'saved-session');
  assert.equal(get('send').disabled, false);
  assert.equal(get('stop').disabled, true);
  assert.match(get('status').textContent, /continue/);
  const partial = get('chat').children[1];
  assert.equal(partial.children[0].textContent, 'Qode (interrupted)');
  assert.equal(partial.children[1].textContent, '<script>untrusted partial text</script>');
  get('prompt').value = 'continue';
  await get('send').onclick();
  assert.equal(calls.at(-1).body.session_id, 'saved-session');
  assert.equal(calls.at(-1).body.prompt, 'continue');
  assert.equal(get('chat').children.at(-1).children[0].textContent, 'Qode');
  assert.equal(get('chat').children.at(-1).children[1].textContent, 'Continued reply');
  console.log('Browser handler checks passed: Stop, partial text, same-session continuation.');
}

main().catch(error => { console.error(error); process.exitCode = 1; });
