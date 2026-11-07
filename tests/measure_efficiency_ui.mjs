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
  const completedTurns = () => {
    if (!config.nativeEvents || !fs.existsSync(config.nativeEvents)) return 0;
    return fs.readFileSync(config.nativeEvents, 'utf8').split('\n').filter(line => {
      try { const row = JSON.parse(line); return row.type === 'turn_end' && row.reason === 'completed'; }
      catch { return false; }
    }).length;
  };
  for (const prompt of config.prompts ?? [config.prompt]) {
    const before = completedTurns();
    await page.focus('[contenteditable="true"]');
    await page.keyboard.sendCharacter(prompt);
    started ??= performance.now();
    await page.keyboard.press('Enter');
    if (config.prompts) {
      const deadline = performance.now() + 20000;
      while (completedTurns() <= before) {
        if (performance.now() > deadline) throw Error('Private native turn did not complete');
        await new Promise(resolve => setTimeout(resolve, 50));
      }
    }
    await page.waitForSelector('[data-qode-task-progress="completed"]', {timeout: 20000});
  }
  const text = await page.evaluate(() => document.body.innerText);
  if (text.split('DISCOVERY_DONE').length < 3 || errors.length) throw new Error('Private web fixture failed');
  process.stdout.write(JSON.stringify({turn_ms: performance.now() - started}));
} finally {
  await browser.close();
}
