// Same live web agent must adopt edits at the following turn boundary.
import assert from 'node:assert/strict';
export async function exerciseToolDiscovery(page) {
  const session = await page.evaluate(() => [...document.querySelectorAll('button')]
    .find(button => button.textContent === 'Chat settings').dataset.sessionId);
  const mode = (value, catalog = 'general') => page.evaluate(async ({session, value, catalog}) => {
    const post = async input => {
      const response = await fetch('/api/qode/thread-settings', {method: 'POST',
        headers: {'Content-Type': 'application/json'}, body: JSON.stringify(input)});
      if (!response.ok) throw new Error('Fixture settings failed');
      return response.json();
    };
    const record = await post({action: 'read', session_id: session});
    await post({action: 'save', session_id: session, revision: record.revision,
      settings: {...record.settings, context_tokens: 32768, tool_loading: value, tool_catalog: catalog}});
  }, {session, value, catalog});
  for (const value of ['eager', 'compact', 'lazy']) {
    await mode(value);
    const marker = 'DISCOVERY_MODE_' + value;
    await page.type('[contenteditable="true"]', marker);
    await page.keyboard.press('Enter');
    await page.waitForFunction(marker => document.body.innerText.includes('DONE_' + marker), {timeout: 20000}, marker)
      .catch(async error => { console.log(await page.evaluate(() => document.body.innerText.slice(-5000))); throw error; });
  }
  for (const catalog of ['coding', 'general']) {
    await mode('lazy', catalog);
    const marker = 'DISCOVERY_CATALOG_' + catalog;
    await page.type('[contenteditable="true"]', marker);
    await page.keyboard.press('Enter');
    await page.waitForFunction(marker => document.body.innerText.includes('DONE_' + marker), {timeout: 20000}, marker);
  }
  for (const marker of ['DISCOVERY_HARNESS_GUIDANCE', 'DISCOVERY_HARNESS_FOLLOWUP']) {
    await page.type('[contenteditable="true"]', marker);
    await page.keyboard.press('Enter');
    await page.waitForFunction(marker => document.body.innerText.includes('DONE_' + marker), {timeout: 20000}, marker);
  }
  assert.equal(await page.$eval('[contenteditable="true"]', element => element.innerText), '');
  console.log('Tool discovery web: eager/lazy updates and deferred harness guidance persist across subsequent turns.');
}
