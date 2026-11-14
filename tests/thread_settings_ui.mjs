// Actual native web controls and authenticated store, using temporary conversations.
import assert from 'node:assert/strict';

export async function exerciseThreadSettings(page) {
  const dialog = '[role="dialog"][aria-label="Chat settings"]';
  let sessionId;
  const observe = request => {
    if (!request.url().endsWith('/api/qode/thread-settings') || request.method() !== 'POST') return;
    const body = JSON.parse(request.postData());
    if (body.action === 'read') sessionId = body.session_id;
  };
  page.on('request', observe);
  const click = async (text, scope = '') => {
    assert.equal(await page.evaluate(({text, scope}) => {
      const root = scope ? document.querySelector(scope) : document;
      const button = [...(root?.querySelectorAll('button') || [])].find(item => item.textContent === text);
      if (!button || button.disabled) return false;
      button.click(); return true;
    }, {text, scope}), true, 'Missing enabled control: ' + text);
  };
  const select = (label, value) => page.select(dialog + ' select[aria-label="' + label + ' preset"]', String(value));
  const open = async () => {
    await click('Chat settings');
    await page.waitForSelector(dialog + ' select[aria-label="Context tokens preset"]', {timeout: 10000})
      .catch(async error => { throw new Error('Chat settings did not load: ' +
        await page.evaluate(() => document.body.innerText.slice(-6000)), {cause: error}); });
    assert.match(sessionId, /^session-/);
    assert.equal(await page.$eval(dialog, element => {
      const box = element.getBoundingClientRect();
      return box.left >= 0 && box.right <= innerWidth && box.top >= 0 && box.bottom <= innerHeight
        && element.contains(document.elementFromPoint(box.left + 10, box.top + 10));
    }), true, 'Chat settings must remain visible beside the native sidebar and browser panel');
  };
  const post = input => page.evaluate(async input => {
    const response = await fetch('/api/qode/thread-settings', {method: 'POST',
      headers: {'Content-Type': 'application/json'}, body: JSON.stringify(input)});
    const value = await response.json();
    if (!response.ok) throw new Error(value.error);
    return value;
  }, input);
  const save = async () => {
    await click('Save chat settings', dialog);
    await page.waitForFunction(selector => document.querySelector(selector)?.textContent.includes('Saved for this chat'), {}, dialog);
  };
  try {
    await page.type('[contenteditable="true"]', 'UNSENT_SETTINGS_DRAFT');
    await open();
    const first = sessionId;
    const loading = dialog + ' select[aria-label="Advanced tool loading"]';
    assert.equal(await page.$eval(dialog + ' .qode-settings-advanced', element => element.open), false);
    assert.match(await page.$eval(dialog, element => element.textContent), /Saved tool policy: Auto/);
    await page.click(dialog + ' .qode-settings-advanced > summary');
    assert.equal(await page.$eval(loading, element => element.value), 'lazy');
    await page.select(loading, 'eager');
    await save();
    assert.equal((await post({action: 'read', session_id: first})).settings.tool_loading, 'eager');
    await page.select(loading, 'lazy');
    await select('Context tokens', 65536);
    await select('Maximum output tokens', 1024);
    await select('Temperature', .3);
    await save();
    assert.deepEqual((await post({action: 'read', session_id: first})).settings,
      {context_tokens: 65536, max_output_tokens: 1024, temperature: .3, tool_loading: 'lazy', tool_catalog: 'auto'});

    await select('Context tokens', 'custom');
    const custom = dialog + ' input[aria-label="Custom Context tokens"]';
    await page.focus(custom);
    await page.keyboard.down('Control'); await page.keyboard.press('a'); await page.keyboard.up('Control');
    await page.type(custom, '49152');
    await save();
    // Simulate status and launch-override metadata without changing saved values,
    // actual launch configuration, or the loaded inference model.
    await page.evaluate(() => {
      window.__qodeFixtureFetch = window.fetch;
      window.fetch = async (...args) => {
        const response = await window.__qodeFixtureFetch(...args);
        if (args[0] === '/api/qode/thread-settings') {
          const record = await response.json();
          record.execution_overrides = {context_tokens: 8192, max_output_tokens: 256, temperature: .9};
          return Response.json(record, {status: response.status});
        }
        if (args[0] !== '/api/qode/model-state') return response;
        const state = await response.json();
        state.model = {...state.model, id: 'other-fixture', name: 'Other fixture', contextWindow: 16384,
          loadedContextTokens: 16384};
        return Response.json(state);
      };
    });
    await page.waitForFunction(selector => document.querySelector(selector)?.textContent.includes('Effective chat budget: 16,384 tokens'), {}, dialog);
    assert.equal(await page.$eval(custom, input => input.value), '49152');
    assert.equal((await post({action: 'read', session_id: first})).settings.context_tokens, 49152);
    await click('Reload saved values', dialog);
    await page.waitForFunction(selector => document.querySelector(selector)?.textContent.includes('Effective chat budget: 8,192 tokens'), {}, dialog);
    assert.match(await page.$eval(dialog, element => element.textContent),
      /Temporary launch overrides: context 8,192 tokens; maximum output 256 tokens; temperature 0.9/);
    assert.equal(await page.$eval(custom, input => input.value), '49152');
    assert.equal(await page.$eval(dialog + ' select[aria-label="Maximum output tokens preset"]', input => input.value), '1024');
    assert.equal(await page.$eval(dialog + ' select[aria-label="Temperature preset"]', input => input.value), '0.3');
    await page.evaluate(() => { window.fetch = window.__qodeFixtureFetch; delete window.__qodeFixtureFetch; });

    // A concurrent save must surface the conflict and preserve this editor's draft.
    const concurrent = await post({action: 'read', session_id: first});
    await post({action: 'save', session_id: first, revision: concurrent.revision,
      settings: {...concurrent.settings, temperature: .5}});
    await select('Temperature', .7);
    await click('Save chat settings', dialog);
    await page.waitForFunction(selector => document.querySelector(selector)?.textContent.includes('changed in another window'), {}, dialog);
    assert.equal(await page.$eval(dialog + ' select[aria-label="Temperature preset"]', input => input.value), '0.7');
    await click('Reload saved values', dialog);
    await page.waitForFunction(selector => document.querySelector(selector)?.value === '0.5', {},
      dialog + ' select[aria-label="Temperature preset"]');
    await page.screenshot({path: '/tmp/qode-thread-settings-web.png'});
    await click('Close', dialog);
    assert.equal(await page.$eval('[contenteditable="true"]', input => input.innerText), 'UNSENT_SETTINGS_DRAFT');

    await page.click('button[aria-label="New session"]');
    await page.waitForFunction(previous => [...document.querySelectorAll('button')].some(button =>
      button.textContent === 'Chat settings' && !button.disabled && button.dataset.sessionId !== previous), {}, first);
    await open();
    const second = sessionId;
    assert.notEqual(second, first);
    await select('Context tokens', 8192);
    await select('Maximum output tokens', 512);
    await save();
    assert.equal((await post({action: 'read', session_id: second})).settings.context_tokens, 8192);
    assert.deepEqual((await post({action: 'read', session_id: first})).settings,
      {context_tokens: 49152, max_output_tokens: 1024, temperature: .5, tool_loading: 'lazy', tool_catalog: 'auto'});
    assert.equal((await post({action: 'read', session_id: second})).settings.tool_loading, undefined);

    const reasoning = dialog + ' select[aria-label="Reasoning effort"]';
    assert.deepEqual(await page.$eval(reasoning, element => Array.from(element.options, option => option.value)),
      ['auto', 'off', 'on']);
    assert.match(await page.$eval(dialog, element => element.textContent), /Model default uses the provider setting; Qode does not choose effort from the task/);
    assert.match(await page.$eval(dialog, element => element.textContent), /On\/Off thinking, without graded effort levels/);
    const submit = async marker => {
      await click('Close', dialog);
      await page.type('[contenteditable="true"]', marker);
      await page.keyboard.press('Enter');
      await page.waitForFunction(marker => document.body.innerText.includes('DONE_' + marker), {}, marker);
      await page.waitForSelector('[data-qode-task-progress="completed"]');
    };
    await page.select(reasoning, 'on');
    const budget = dialog + ' select[aria-label="Reasoning token budget preset"]';
    await page.waitForSelector(budget);
    assert.deepEqual(await page.$eval(budget, element => Array.from(element.options, option => option.value)),
      ['64', '128', '256', 'custom']);
    await page.select(budget, '64');
    await page.waitForFunction(selector => document.querySelector(selector)?.textContent.includes(
      'Budget left after the full thinking cap: 448 tokens'), {}, dialog);
    await select('Maximum output tokens', 'custom');
    const output = dialog + ' input[aria-label="Custom Maximum output tokens"]';
    await page.$eval(output, input => {
      const set = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value').set;
      set.call(input, '32'); input.dispatchEvent(new Event('input', {bubbles: true}));
    });
    const customBudget = dialog + ' input[aria-label="Custom Reasoning token budget"]';
    await page.waitForFunction(selector => document.querySelector(selector)?.max === '31', {}, customBudget);
    assert.equal(await page.$eval(customBudget, input => input.checkValidity()), false);
    assert.match(await page.$eval(dialog, element => element.textContent), /Lower the thinking cap or increase maximum output before saving/);
    await select('Maximum output tokens', 512);
    await page.waitForFunction(selector => document.querySelector(selector)?.textContent.includes(
      'Budget left after the full thinking cap: 448 tokens'), {}, dialog);
    await save();
    const active = await post({action: 'read', session_id: second});
    assert.equal(active.settings.reasoning_budget_tokens, 64);
    await assert.rejects(post({action: 'save', session_id: second, revision: active.revision,
      settings: {...active.settings, reasoning_effort: 'high', reasoning_budget_tokens: undefined},
      reasoning: {options: [{value: 'high', label: 'High'}]}}), /supported/);
    await submit('REASONING_MODE_budget');
    await open();
    await page.click(dialog + ' .qode-settings-advanced > summary');
    await click('Inspect tool access', dialog);
    await page.waitForFunction(selector => document.querySelector(selector)?.textContent.includes('Last model request admitted'), {}, dialog);
    assert.match(await page.$eval(dialog, element => element.textContent), /Full context per simultaneous chat is unverified/);
    await click('Reset discovered tools', dialog);
    await page.waitForFunction(selector => document.querySelector(selector)?.textContent.includes('Discovered groups reset'), {}, dialog);
    const denied = await fetch(new URL('/api/qode/tools', page.url()), {method: 'POST',
      headers: {'Content-Type': 'application/json'}, body: JSON.stringify({action: 'read', session_id: second})});
    assert.ok([401, 403].includes(denied.status), 'Tool inspection must require the native owner authentication');
    await denied.body?.cancel();
    await page.select(reasoning, 'off');
    await save();
    assert.equal((await post({action: 'read', session_id: second})).settings.reasoning_budget_tokens, undefined);
    await submit('REASONING_MODE_off');
    await open();
    await page.select(reasoning, 'auto');
    await save();
    await submit('REASONING_MODE_auto');
    console.log('Chat settings UI: presets, custom values, draft/model-change retention, stale saves, independent chats and reasoning controls passed.');
  } finally {
    page.off('request', observe);
    await page.evaluate(() => {
      if (window.__qodeFixtureFetch) { window.fetch = window.__qodeFixtureFetch; delete window.__qodeFixtureFetch; }
    });
  }
}
