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
  const composer = '[contenteditable="true"]';
  await page.waitForSelector(composer);
  async function turn(prompt) {
    const previous = await page.evaluate(() => document.body.innerText.split('DISCOVERY_DONE').length);
    await page.type(composer, prompt);
    const started = performance.now();
    await page.keyboard.press('Enter');
    await page.waitForFunction(count => document.body.innerText.split('DISCOVERY_DONE').length >= count,
      {timeout: 20000}, previous + prompt.split('DISCOVERY_DONE').length);
    await page.waitForSelector('[data-qode-task-progress="completed"]', {timeout: 20000});
    return performance.now() - started;
  }
  const turn_ms = await turn(config.prompt);
  if (config.followup) await turn(config.followup);
  if (errors.length) throw new Error('Private web fixture failed');
  process.stdout.write(JSON.stringify({turn_ms}));
} finally {
  await browser.close();
}
