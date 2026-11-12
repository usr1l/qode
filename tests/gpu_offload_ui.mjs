// Actual native settings controls and authenticated temporary model profiles.
import assert from 'node:assert/strict';

export async function exerciseGpuOffload(page) {
  const dialog = '[data-shortcut-modal="settings"]';
  const preset = dialog + ' select[aria-label="GPU offload (%) preset"]';
  const custom = dialog + ' input[aria-label="Custom GPU offload (%)"]';
  const post = input => page.evaluate(async input => {
    const response = await fetch('/api/qode/model-settings', {method: 'POST',
      headers: {'Content-Type': 'application/json'}, body: JSON.stringify(input)});
    const value = await response.json();
    if (!response.ok) throw new Error(value.error);
    return value;
  }, input);
  const click = async (text, scope = '') => {
    assert.equal(await page.evaluate(({text, scope}) => {
      const root = scope ? document.querySelector(scope) : document;
      const control = [...(root?.querySelectorAll('button, [role="menuitem"]') || [])]
        .find(item => item.textContent.trim() === text);
      if (!control || control.disabled) return false;
      control.click(); return true;
    }, {text, scope}), true, 'Missing enabled control: ' + text);
  };
  const initial = await post({action: 'read', key: 'other'});
  const untouched = await post({action: 'read', key: 'fixture'});
  const state = () => page.evaluate(async () => (await fetch('/api/qode/model-state')).json());
  const loaded = (await state()).model;
  let saves = 0;
  const observe = request => {
    if (request.url().endsWith('/api/qode/model-settings') && request.method() === 'POST'
        && JSON.parse(request.postData()).action === 'save') saves++;
  };
  const save = async ratio => {
    const responsePromise = page.waitForResponse(response => {
      if (!response.url().endsWith('/api/qode/model-settings') || response.request().method() !== 'POST') return false;
      const input = JSON.parse(response.request().postData());
      return input.action === 'save' && input.key === 'other';
    });
    await click('Save model defaults', dialog);
    const response = await responsePromise;
    assert.equal(response.ok(), true);
    const record = await response.json();
    assert.deepEqual(record.settings, {...initial.settings, model_load_options: {
      ...initial.settings.model_load_options, gpu: {...initial.settings.model_load_options?.gpu, ratio},
    }}, 'Only the selected model GPU ratio should change');
    await page.waitForFunction(selector => !document.querySelector(selector)?.disabled, {}, preset);
    assert.equal((await post({action: 'read', key: 'other'})).settings.model_load_options.gpu.ratio, ratio);
  };
  const enter = async value => {
    await page.focus(custom);
    await page.keyboard.down('Control'); await page.keyboard.press('a'); await page.keyboard.up('Control');
    await page.type(custom, value);
  };
  page.on('request', observe);
  try {
    // The native account menu owns the Settings launcher.
    await page.click('button[aria-label="Account menu"]');
    await page.waitForFunction(() => [...document.querySelectorAll('button, [role="menuitem"]')]
      .some(item => item.textContent.trim() === 'Settings'));
    await click('Settings');
    await page.waitForSelector(dialog);
    await click('Local model defaults', dialog);
    await page.waitForSelector(preset);
    await page.select(dialog + ' section > label > select', 'other');
    await page.waitForSelector(custom);
    assert.equal(await page.$eval(custom, input => input.placeholder), 'Inherited default');
    assert.deepEqual(await page.$eval(preset, select => [...select.options].map(option => [option.value, option.textContent])),
      [['0', '0%'], ['0.08', '8%'], ['0.25', '25%'], ['0.5', '50%'], ['0.75', '75%'], ['1', '100%'], ['custom', 'Custom value...']]);
    assert.match(await page.$eval(dialog, element => element.textContent), /layers/);
    assert.match(await page.$eval(dialog, element => element.textContent), /VRAM/);

    for (const ratio of [.08, 0, 1]) {
      await page.select(preset, String(ratio));
      await save(ratio);
    }
    await page.select(preset, 'custom');
    assert.equal(await page.$eval(custom, input => input.value), '100');
    assert.deepEqual(await page.$eval(custom, input => [input.min, input.max]), ['0', '100']);
    await enter('12.5');
    await save(.125);
    assert.equal(await page.$eval(custom, input => input.value), '12.5');

    const validSaves = saves;
    for (const value of ['100.1', '-1']) {
      await enter(value);
      assert.equal(await page.$eval(custom, input => input.checkValidity()), false);
      await click('Save model defaults', dialog);
      assert.equal(saves, validSaves, 'Invalid percentage must not submit the form');
      assert.equal((await post({action: 'read', key: 'other'})).settings.model_load_options.gpu.ratio, .125);
    }
    await enter('95');
    await save(.95);
    assert.deepEqual(await post({action: 'read', key: 'fixture'}), untouched);
    assert.deepEqual((await state()).model, loaded, 'Saving offload must not reload the shared model');
    await page.screenshot({path: '/tmp/qode-gpu-offload-web.png'});
    await page.keyboard.press('Escape');
    console.log('GPU offload UI: percentage presets, custom fractions, endpoints, validation and isolated saves passed.');
  } catch (error) {
    console.log('GPU settings UI state:', await page.evaluate(() => document.body.innerText.slice(-7000)));
    throw error;
  } finally { page.off('request', observe); }
}
