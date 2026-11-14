// Actual native web panel, authenticated route and no prompt submission.
import fs from 'node:fs';
import {createRequire} from 'node:module';
import assert from 'node:assert/strict';
const config = JSON.parse(fs.readFileSync(0, 'utf8'));
const puppeteer = createRequire(config.package)('puppeteer-core');
const browser = await puppeteer.launch({executablePath: config.executable, headless: true,
  userDataDir: config.profile, defaultViewport: {width: 1200, height: 950}});
try {
  const page = await browser.newPage();
  const errors = [];
  page.on('pageerror', error => errors.push(error.message));
  try {
  await page.goto(config.url);
  const clickText = text => page.evaluate(value => {
    const button = [...document.querySelectorAll('button')].find(node => node.innerText.trim() === value);
    button?.click(); return Boolean(button);
  }, text);
  // A fresh isolated native profile displays its preview notice asynchronously.
  // Dismiss that actual modal before interacting with the underlying workspace.
  await page.waitForFunction(() => document.body.innerText.includes('Preview Notice'), {timeout: 15000});
  assert.equal(await clickText('Continue'), true);
  await page.waitForFunction(() => !document.body.innerText.includes('Preview Notice'));
  await page.waitForFunction(() => [...document.querySelectorAll('button')]
    .some(button => button.innerText.trim() === 'Choose workspace'), {timeout: 15000});
  await clickText('Choose workspace');
  await page.waitForSelector('button[aria-label="Edit path"]');
  // The picker initially displays controls while its home listing is pending.
  // Enter edit mode only after that listing has landed, so it cannot replace it.
  await page.waitForFunction(() => document.querySelector('[role="dialog"] [role="navigation"] button'));
  // The server's isolated HOME is the fixture workspace, so its native picker
  // opens on that directory without exercising unrelated path-edit focus.
  await page.waitForFunction(() => [...document.querySelectorAll('button')]
    .some(button => button.innerText.trim() === 'Open' && !button.disabled), {timeout: 10000});
  await clickText('Open');
  await page.waitForSelector('[contenteditable="true"]');
  await page.type('[contenteditable="true"]', 'UNSENT_SKILL_PREFLIGHT_DRAFT');
  const selector = '[data-qode-skill-preflight]';
  await page.waitForSelector(selector, {timeout: 15000}).catch(async error => {
    throw new Error('Skill panel did not mount: ' + JSON.stringify({errors,
      text: await page.evaluate(() => document.body.innerText.slice(-3000))}), {cause: error});
  });
  await page.click(selector + ' summary');
  await page.waitForFunction(selector => [...document.querySelector(selector).querySelectorAll('button')]
    .some(button => button.textContent === 'Check prerequisites' && !button.disabled), {}, selector);
  const checks = [];
  page.on('request', request => {if (request.url().endsWith('/api/qode/skills/check')) checks.push(request.url());});
  const [listing] = await Promise.all([
    page.waitForResponse(response => response.url().endsWith('/api/qode/skills/list')),
    page.evaluate(selector => [...document.querySelector(selector).querySelectorAll('button')]
      .find(button => button.textContent === 'List native skills').click(), selector),
  ]);
  const catalog = await listing.json();
  assert.equal(listing.status(), 200, JSON.stringify(catalog));
  assert.equal(catalog.schema, 'qode.skill-list');
  assert.equal(catalog.coverage.definitions_loaded, false);
  assert.equal(catalog.coverage.prerequisites, 'unchecked');
  assert.equal(catalog.skills.find(skill => skill.name === 'preflight-fixture').prerequisites, 'unchecked');
  await page.waitForSelector(selector + ' select[aria-label="Discovered skill"]');
  await page.select(selector + ' select[aria-label="Discovered skill"]', 'preflight-fixture');
  assert.equal(await page.$eval(selector + ' input[aria-label="Skill name"]', input => input.value), 'preflight-fixture');
  assert.equal(checks.length, 0, 'Listing and selecting must not automatically preflight skills');
  const [response] = await Promise.all([
    page.waitForResponse(response => response.url().endsWith('/api/qode/skills/check')),
    page.click(selector + ' button[type="submit"]'),
  ]);
  const result = await response.json();
  assert.equal(checks.length, 1);
  assert.equal(response.status(), 200, JSON.stringify(result));
  assert.equal(result.schema, 'qode.skill-preflight');
  assert.equal(result.name, 'preflight-fixture');
  assert.equal(result.skill.source, 'project-agents');
  assert.ok(result.skill.path.startsWith(config.workspace + '/'));
  assert.equal(result.coverage.model_requests, 0);
  assert.equal(result.coverage.skill_scripts_executed, false);
  assert.equal(result.status, 'limited');
  assert.ok(result.checks.some(row => row.kind === 'files' && row.name === 'helper.sh' && row.status === 'found'));
  await page.waitForFunction(selector => document.querySelector(selector)?.textContent.includes('preflight-fixture: limited'), {}, selector);
  assert.match(await page.$eval(selector + ' select[aria-label="Discovered skill"]', select => select.selectedOptions[0].textContent),
    /prerequisites declared; limited/);
  assert.equal(await page.$eval('[contenteditable="true"]', element => element.innerText), 'UNSENT_SKILL_PREFLIGHT_DRAFT');
  assert.deepEqual(errors, []);
  console.log('Native skill panel: bounded authenticated discovery, explicit selected check, preserved draft and zero model requests.');
  } catch (error) {
    console.error(JSON.stringify({errors, text: await page.evaluate(() => document.body.innerText.slice(-6000)),
      panel: await page.evaluate(() => document.querySelector('[data-qode-skill-preflight]')?.outerHTML)}));
    throw error;
  }
} finally { await browser.close(); }
