// Actual authenticated native web diagnostics with a private browser profile.
import assert from 'node:assert/strict';
import fs from 'node:fs';
import {createRequire} from 'node:module';
const config = JSON.parse(fs.readFileSync(0, 'utf8'));
const puppeteer = createRequire(config.package)('puppeteer-core');
const browser = await puppeteer.launch({executablePath: config.executable, headless: true,
  userDataDir: config.profile, defaultViewport: {width: 1450, height: 1000}});
try {
  const page = await browser.newPage(), errors = [], consoleErrors = [];
  page.on('pageerror', error => errors.push(error.message));
  page.on('console', message => { if (message.type() === 'error') consoleErrors.push(message.text()); });
  await page.goto(config.url);
  const click = text => page.evaluate(text => {
    [...document.querySelectorAll('button')].find(button => button.innerText.trim() === text)?.click();
  }, text);
  await page.waitForFunction(() => document.body.innerText.includes('Failed to load plugins')
    || [...document.querySelectorAll('button')].some(button => button.innerText.trim() === 'Continue'));
  if (await page.evaluate(() => document.body.innerText.includes('Failed to load plugins')))
    throw new Error('Controlled native plugin activation failed: ' + [...errors, ...consoleErrors].join('; '));
  await click('Continue');
  await page.waitForFunction(() => ![...document.querySelectorAll('button')].some(button => button.innerText.trim() === 'Continue'));
  await page.waitForFunction(() => [...document.querySelectorAll('button')].some(button => button.innerText.trim() === 'Choose workspace'));
  await click('Choose workspace');
  await page.waitForSelector('button[aria-label="Edit path"]');
  await page.click('button[aria-label="Edit path"]');
  await page.waitForSelector('input[aria-label="Edit path"]');
  await page.focus('input[aria-label="Edit path"]');
  await page.keyboard.down('Control'); await page.keyboard.press('a'); await page.keyboard.up('Control');
  await page.type('input[aria-label="Edit path"]', config.workspace); await page.keyboard.press('Enter');
  await new Promise(resolve => setTimeout(resolve, 300)); await click('Open');
  await page.waitForSelector('[contenteditable="true"]');
  await page.type('[contenteditable="true"]', 'Read evidence.txt, then reply DIAGNOSTIC_DONE.');
  await page.keyboard.press('Enter');
  await page.waitForSelector('[data-qode-task-progress="completed"]', {timeout: 20000});
  await page.waitForSelector('.qode-performance-details summary');
  const ready = page.waitForResponse(response => response.url().includes('/api/qode/diagnostics?') && response.status() === 200);
  await page.click('.qode-performance-details summary');
  const response = await ready, snapshot = await response.json();
  assert.equal(snapshot.schema, 'qode.diagnostics'); assert.equal(snapshot.version, 1);
  assert.equal(snapshot.coverage.relay, 'available');
  const unauthenticated = await fetch(response.url());
  assert([401, 403].includes(unauthenticated.status));
  await page.waitForFunction(() => document.querySelector('.qode-performance-details').textContent.includes('input 23'));
  assert.equal(await page.$eval('.qode-performance-details button', button => button.textContent), 'Export numerical snapshot');
  process.stderr.write('Controlled web diagnostics and authentication passed.\n');
  const api = response.url();
  // Native commands run on the existing idle Standard preset, with no model
  // request for /context and native durable compaction after controlled history.
  await page.type('[contenteditable="true"]', '/context'); await page.keyboard.press('Enter');
  await page.waitForFunction(() => document.body.innerText.includes('"measurement_basis"'), {timeout: 15000});
  const contextAfter = await page.evaluate(async api => (await fetch(api, {credentials: 'same-origin'})).json(), api);
  assert.equal(contextAfter.model_requests, 2);
  process.stderr.write('Controlled Standard web /context passed without inference.\n');
  for (let index = 0; index < 2; index++) {
    const previous = await page.evaluate(() => document.body.innerText.split('DIAGNOSTIC_DONE').length);
    await page.focus('[contenteditable="true"]');
    await page.keyboard.sendCharacter('Remember correction FLAG=42. Preserve current task state. ' + 'PRIVATE_HISTORY '.repeat(1000));
    await page.keyboard.press('Enter');
    await page.waitForFunction(previous => document.body.innerText.split('DIAGNOSTIC_DONE').length > previous,
      {timeout: 15000}, previous);
    await page.waitForSelector('[data-qode-task-progress="completed"]', {timeout: 15000});
  }
  await page.type('[contenteditable="true"]', '/compact'); await page.keyboard.press('Enter');
  await page.waitForFunction(async api => {
    const value = await (await fetch(api, {credentials: 'same-origin'})).json();
    return value.compaction?.count === 1 && value.compaction.active === 0;
  }, {timeout: 15000}, api);
  const compaction = await page.evaluate(async api => (await fetch(api, {credentials: 'same-origin'})).json(), api);
  assert.equal(compaction.compaction.durable_progress, true);
  assert(compaction.compaction.after_tokens < compaction.compaction.before_tokens);
  assert.equal(compaction.compaction.measurement_basis, 'native-estimate');
  process.stderr.write('Controlled Standard web /compact committed durable context reduction.\n');
  assert.deepEqual(errors, []);
  assert(!JSON.stringify(snapshot).includes('PRIVATE'));
  process.stdout.write(JSON.stringify({snapshot, compaction}));
} catch (error) {
  const pages = await browser.pages(), page = pages.at(-1);
  const text = page ? await page.evaluate(() => document.body.innerText).catch(() => '') : '';
  throw new Error(error.message + '\nControlled page: ' + text.slice(0, 1200));
} finally { await browser.close(); }
