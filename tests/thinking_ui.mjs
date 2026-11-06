// Exercise the real authenticated native web editor before a controlled turn.
import assert from 'node:assert/strict';

export async function selectThinking(page, value) {
  await page.click('button[aria-label="Chat settings"]');
  const dialog = '[role="dialog"][aria-label="Chat settings"]';
  const select = dialog + ' select[aria-label="Thinking"]';
  await page.waitForSelector(select);
  assert.deepEqual(await page.$eval(select, element => [...element.options].map(option =>
    [option.value, option.textContent])), [['default', 'Default (model behavior)'], ['none', 'Off'], ['medium', 'On']]);
  await page.select(select, value);
  await page.$eval(dialog, element => [...element.querySelectorAll('button')]
    .find(button => button.textContent === 'Save chat settings').click());
  await page.waitForFunction(selector => document.querySelector(selector)?.textContent.includes('Saved for this chat'), {}, dialog);
  const stored = await page.evaluate(async () => {
    const session_id = document.querySelector('button[aria-label="Chat settings"]').dataset.sessionId;
    const result = await fetch('/api/qode/thread-settings', {method: 'POST',
      headers: {'Content-Type': 'application/json'}, body: JSON.stringify({action: 'read', session_id})});
    return result.json();
  });
  assert.equal(stored.settings.reasoning_effort, value === 'default' ? undefined : value);
  const forged = await page.evaluate(async record => {
    const result = await fetch('/api/qode/thread-settings', {method: 'POST',
      headers: {'Content-Type': 'application/json'}, body: JSON.stringify({action: 'save',
        session_id: record.session_id, revision: record.revision,
        settings: {...record.settings, reasoning_effort: 'high'},
        model: {reasoning: {options: [{value: 'high', label: 'High'}]}}})});
    return {status: result.status, body: await result.json()};
  }, stored);
  assert.equal(forged.status, 400);
  assert.match(forged.body.error, /supported/);
  await page.$eval(dialog, element => [...element.querySelectorAll('button')]
    .find(button => button.textContent === 'Close').click());
}
