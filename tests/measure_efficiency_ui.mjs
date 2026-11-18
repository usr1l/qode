// Actual Standard web, dedicated temporary Chrome profile and a fake provider.
import fs from 'node:fs';
import {createRequire} from 'node:module';
import {performance} from 'node:perf_hooks';
const config = JSON.parse(fs.readFileSync(0, 'utf8'));
const puppeteer = createRequire(config.package)('puppeteer-core');
const browser = await puppeteer.launch({executablePath: config.executable, headless: true,
  userDataDir: config.profile, defaultViewport: {width: 1450, height: 1000}});
try {
  const page = await browser.newPage(), errors = [];
  if (config.timeZone) await page.emulateTimezone(config.timeZone);
  page.on('pageerror', error => errors.push(error.message));
  await page.goto(config.url);
  await new Promise(resolve => setTimeout(resolve, 1500));
  const click = text => page.evaluate(text => {
    [...document.querySelectorAll('button')].find(button => button.innerText.trim() === text)?.click();
  }, text);
  await click('Continue');
  await click('Choose workspace');
  await page.waitForSelector('button[aria-label="Edit path"]');
  await page.click('button[aria-label="Edit path"]');
  await page.focus('input[aria-label="Edit path"]');
  await page.keyboard.down('Control'); await page.keyboard.press('a'); await page.keyboard.up('Control');
  await page.type('input[aria-label="Edit path"]', config.workspace); await page.keyboard.press('Enter');
  await new Promise(resolve => setTimeout(resolve, 300));
  await click('Open');
  await page.waitForSelector('[contenteditable="true"]');
  let started;
  let expectedOccurrences = 0;
  for (const prompt of config.prompts ?? [config.prompt]) {
    await page.focus('[contenteditable="true"]');
    if (config.prompts) await page.keyboard.sendCharacter(prompt);
    else await page.type('[contenteditable="true"]', prompt);
    started ??= performance.now();
    await page.keyboard.press('Enter');
    expectedOccurrences += prompt.split('DISCOVERY_DONE').length;
    await page.waitForFunction(expected => document.body.innerText.split('DISCOVERY_DONE').length - 1 >= expected,
      {timeout: 20000}, expectedOccurrences);
    await page.waitForSelector('[data-qode-task-progress="completed"]', {timeout: 20000});
  }
  if (errors.length)
    throw new Error('Private web fixture failed');
  process.stdout.write(JSON.stringify({turn_ms: performance.now() - started}));
} finally {
  await browser.close();
}
