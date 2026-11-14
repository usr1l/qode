// Same live web agent must adopt edits at the following turn boundary.
import assert from 'node:assert/strict';
export async function exerciseToolDiscovery(page) {
  const session = await page.evaluate(() => [...document.querySelectorAll('button')]
    .find(button => button.textContent === 'Chat settings').dataset.sessionId);
  const mode = value => page.evaluate(async ({session, value}) => {
    const post = async input => {
      const response = await fetch('/api/qode/thread-settings', {method: 'POST',
        headers: {'Content-Type': 'application/json'}, body: JSON.stringify(input)});
      if (!response.ok) throw new Error('Fixture settings failed');
      return response.json();
    };
    const record = await post({action: 'read', session_id: session});
    await post({action: 'save', session_id: session, revision: record.revision,
      settings: {...record.settings, context_tokens: 32768, tool_loading: value}});
  }, {session, value});
  for (const value of ['eager', 'lazy']) {
    await mode(value);
    const marker = 'DISCOVERY_MODE_' + value;
    await page.type('[contenteditable="true"]', marker);
    await page.keyboard.press('Enter');
    await page.waitForFunction(marker => document.body.innerText.includes('DONE_' + marker), {timeout: 20000}, marker)
      .catch(async error => { console.log(await page.evaluate(() => document.body.innerText.slice(-5000))); throw error; });
  }
  assert.equal(await page.$eval('[contenteditable="true"]', element => element.innerText), '');
  console.log('Tool discovery web: same agent adopts eager/lazy preferences on subsequent turns.');
  const dialog = '[role="dialog"][aria-label="Chat settings"]';
  for (const value of ['auto', 'coding', 'general']) {
    await page.type('[contenteditable="true"]', 'UNSENT_CATALOG_DRAFT');
    await page.evaluate(() => [...document.querySelectorAll('button')]
      .find(button => button.textContent === 'Chat settings').click());
    await page.waitForSelector(dialog + ' select[aria-label="Tool policy"]');
    await page.click(dialog + ' .qode-settings-advanced > summary');
    await page.select(dialog + ' select[aria-label="Tool policy"]', value);
    await page.evaluate(selector => [...document.querySelector(selector).querySelectorAll('button')]
      .find(button => button.textContent === 'Save chat settings').click(), dialog);
    await page.waitForFunction(selector => document.querySelector(selector)?.textContent.includes('Saved for this chat'), {}, dialog);
    const settings = await page.evaluate(async session => {
      const response = await fetch('/api/qode/thread-settings?session_id=' + encodeURIComponent(session));
      if (!response.ok) throw Error('Read saved task catalog failed');
      return (await response.json()).settings;
    }, session);
    assert.equal(settings.tool_catalog ?? 'general', value);
    await page.evaluate(selector => [...document.querySelector(selector).querySelectorAll('button')]
      .find(button => button.textContent === 'Close').click(), dialog);
    assert.equal(await page.$eval('[contenteditable="true"]', element => element.innerText), 'UNSENT_CATALOG_DRAFT');
    await page.focus('[contenteditable="true"]');
    await page.keyboard.down('Control'); await page.keyboard.press('a'); await page.keyboard.up('Control');
    const marker = 'CATALOG_MODE_' + value;
    await page.type('[contenteditable="true"]', marker);
    await page.keyboard.press('Enter');
    await page.waitForFunction(marker => document.body.innerText.includes('DONE_' + marker), {timeout: 20000}, marker);
  }
  console.log('Tool policy web: Auto and legacy Coding/General settings persist, preserve drafts and apply on the next turn.');
}
