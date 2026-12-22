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
  assert.equal(await page.$('[data-qode-skill-preflight]'), null);
  const trigger = '[data-qode-task-progress] .qode-performance-trigger';
  const panel = 'dialog.qode-performance-details';
  const cardTop = () => page.$eval('[data-composer-card]', el => el.getBoundingClientRect().top);
  assert.equal(await page.$eval(panel, el => el.open), false);
  const topBefore = await cardTop();
  const ready = page.waitForResponse(response => response.url().includes('/api/qode/diagnostics?') && response.status() === 200);
  await page.focus(trigger);
  await page.keyboard.press('Enter');
  const response = await ready, snapshot = await response.json();
  assert.equal(snapshot.schema, 'qode.diagnostics'); assert.equal(snapshot.version, 1);
  assert.equal(snapshot.coverage.relay, 'available');
  const unauthenticated = await fetch(response.url());
  assert([401, 403].includes(unauthenticated.status));
  await page.waitForFunction(() => document.querySelector('dialog[open]')?.innerText.includes('Input 23'));
  assert.equal(await cardTop(), topBefore, 'Opening diagnostics moved the composer');
  const originalViewport = page.viewport();
  for (const viewport of [originalViewport, {width: 390, height: 760}]) {
    await page.setViewport(viewport);
    assert(await page.$eval(panel, el => {
      const rect = el.getBoundingClientRect(), close = el.querySelector('header button').getBoundingClientRect();
      return el.matches(':modal') && rect.left >= 0 && rect.right <= innerWidth && rect.top >= 0
        && rect.bottom <= innerHeight && el.scrollWidth <= el.clientWidth
        && el.contains(document.elementFromPoint(close.x + close.width / 2, close.y + close.height / 2));
    }), 'Diagnostics dialog must be visible and fit at ' + viewport.width + 'px');
  }
  await page.setViewport(originalViewport);
  const cdp = await page.createCDPSession();
  await cdp.send('Browser.setDownloadBehavior', {behavior: 'allow', downloadPath: config.profile, eventsEnabled: true});
  const saved = new Promise(resolve => cdp.on('Browser.downloadProgress', event => {
    if (event.state === 'completed') resolve();
  }));
  await page.click(panel + ' footer button');
  await saved;
  assert.deepEqual(JSON.parse(fs.readFileSync(config.profile + '/qode-diagnostics-v1.json', 'utf8')), snapshot);
  await page.keyboard.press('Escape');
  await page.waitForSelector(panel, {hidden: true});
  assert(await page.$eval(trigger, el => el === document.activeElement), 'Escape should return focus to the trigger');
  await page.click(trigger);
  await page.click(panel + ' header button');
  await page.waitForSelector(panel, {hidden: true});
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

  // The controlled provider replaces the sole instance when it returns a read
  // tool call. The continuation must fail visibly without reaching that model.
  await page.type('[contenteditable="true"]', 'CHECK_MODEL_REPLACEMENT Read evidence.txt.');
  await page.keyboard.press('Enter');
  await page.waitForSelector('[data-chat-flow-kind="turn-error"]', {visible: true, timeout: 15000});
  await page.waitForSelector('[data-qode-task-progress="failed"]', {timeout: 10000});
  const failed = await page.evaluate(async api => (await fetch(api, {credentials: 'same-origin'})).json(), api);
  assert.equal(failed.tools.completed, 1);

  // Exercise long timers without waiting for a multi-day turn.
  const duration = 93784056;
  let phase = 'completed';
  await page.setRequestInterception(true);
  page.on('request', request => {
    const path = new URL(request.url()).pathname;
    if (path === '/api/qode/task-progress') {
      const last = Date.now() - 383000;
      return request.respond({contentType: 'application/json', body: JSON.stringify({
        phase, label: phase, started_at: last - duration, last_activity_at: last,
        step: 1, requests: 1, tools_completed: 0, tools_failed: 0})});
    }
    if (path === '/api/qode/diagnostics') return request.respond({contentType: 'application/json',
      body: JSON.stringify({...snapshot, duration_ms: duration, first_visible_output_ms: 56,
        model_busy_ms: 3600000, tools: {...snapshot.tools, busy_ms: 60000}})});
    return request.continue();
  });
  await page.waitForFunction(() => document.querySelector('.qode-task-details')?.innerText.includes('Duration 1d 2h 3m 4s'));
  await page.click(trigger);
  await page.waitForFunction(() => {
    const text = document.querySelector('dialog[open]')?.innerText || '';
    return ['1d 2h 3m 4.056s elapsed', 'First output 56ms', 'Model 1h 0m 0s', 'Tools 1m 0s'].every(s => text.includes(s));
  });
  await page.keyboard.press('Escape');
  phase = 'waiting';
  await page.waitForFunction(() => /Last activity 6m \d+s ago/.test(document.querySelector('.qode-task-details')?.innerText));
  assert.deepEqual(errors, []);
  assert(!JSON.stringify(snapshot).includes('PRIVATE'));
  process.stdout.write(JSON.stringify({snapshot, compaction}));
} catch (error) {
  const pages = await browser.pages(), page = pages.at(-1);
  const text = page ? await page.evaluate(() => document.body.innerText).catch(() => '') : '';
  throw new Error(error.message + '\nControlled page: ' + text.slice(0, 1200));
} finally { await browser.close(); }
