// Actual native web rendering, using an isolated viewer profile and controlled pages.
import fs from 'node:fs';
import {createRequire} from 'node:module';
import assert from 'node:assert/strict';
import {exerciseThreadSettings} from './thread_settings_ui.mjs';
import {exerciseGpuOffload} from './gpu_offload_ui.mjs';
import {exerciseToolDiscovery} from './tool_discovery_ui.mjs';
import {exerciseComposer} from './composer_ui.mjs';
const config = JSON.parse(fs.readFileSync(0, 'utf8'));
const puppeteer = createRequire(config.package)('puppeteer-core');
const browser = await puppeteer.launch({executablePath: config.executable, headless: true,
  userDataDir: config.profile, defaultViewport: {width: 1450, height: 1000}});

async function checkSettledActivity(page, outcomeSelector, finalText) {
  const turn = await page.$eval(outcomeSelector, el => el.dataset.chatTurn);
  const scope = '[data-chat-turn="' + turn + '"]';
  const button = scope + ' button[data-turn-process]';
  const end = scope + outcomeSelector;
  async function check(open) {
    await page.waitForFunction(({scope, button, end, open, finalText}) => {
      const control = document.querySelector(button), outcome = document.querySelector(end);
      const visible = el => el && !el.closest('[hidden]') && el.getBoundingClientRect().height > 0;
      const thoughts = [...document.querySelectorAll(scope + '[data-chat-group-part="reasoning"]')];
      const groups = [...document.querySelectorAll(scope + '[data-step-process]')];
      return control?.getAttribute('aria-expanded') === String(open) && !control.disabled
        && visible(outcome) && outcome.innerText.includes(finalText)
        && Boolean(control.compareDocumentPosition(outcome) & Node.DOCUMENT_POSITION_FOLLOWING)
        && thoughts.length > 0 && groups.length > 0
        && thoughts.every(el => !el.closest('[data-step-process]') && Boolean(visible(el)) === open)
        && groups.every(el => Boolean(visible(el)) === open)
        && (!open || thoughts.some(el => el.innerText.includes('I will verify the source.')));
    }, {timeout: 5000}, {scope, button, end, open, finalText});
  }
  await check(false);
  await page.click(button);
  await check(true);
  await page.click(button);
  await check(false);
}
try {
  const page = await browser.newPage();
  const errors = [];
  page.on('pageerror', error => errors.push(error.message));
  await page.goto(config.url);
  await new Promise(resolve => setTimeout(resolve, 2500));
  const clickText = async text => {
    const found = await page.evaluate(value => {
      const element = [...document.querySelectorAll('button')].find(node => node.innerText.trim() === value);
      element?.click(); return Boolean(element);
    }, text);
    return found;
  };
  await clickText('Continue');
  await clickText('Choose workspace');
  await new Promise(resolve => setTimeout(resolve, 500));
  await page.click('button[aria-label="Edit path"]');
  await page.focus('input[aria-label="Edit path"]');
  await page.keyboard.down('Control'); await page.keyboard.press('a'); await page.keyboard.up('Control');
  await page.type('input[aria-label="Edit path"]', config.workspace);
  await page.keyboard.press('Enter');
  await new Promise(resolve => setTimeout(resolve, 400));
  await clickText('Open');
  await new Promise(resolve => setTimeout(resolve, 600));
  await page.waitForSelector('[contenteditable="true"]');
  await page.type('[contenteditable="true"]', 'BROWSER_WEB_TOOL_FIXTURE');
  await page.keyboard.press('Enter');
  await page.waitForFunction(() => document.body.innerText.includes('BROWSER_WEB_DONE'), {timeout: 15000})
    .catch(async error => { console.log(JSON.stringify({text: await page.evaluate(() => document.body.innerText), errors})); throw error; });
  await page.waitForSelector('style[data-plugin-css="@qode/interface-presentation"]');
  console.log('Native web: direct search and page fetch returned sources before browser tools were loaded.');
  const hierarchy = await page.evaluate(() => [...document.querySelectorAll('[data-chat-flow-kind]')].map(element => ({
    kind: element.dataset.chatFlowKind, label: getComputedStyle(element, '::before').content,
    size: getComputedStyle(element).fontSize, border: getComputedStyle(element).borderTopWidth,
    activity: element.querySelector('button[data-turn-process]') && {
      label: getComputedStyle(element.querySelector('button[data-turn-process]'), '::before').content,
      border: getComputedStyle(element.querySelector('button[data-turn-process]')).borderTopWidth,
      height: element.querySelector('button[data-turn-process]').getBoundingClientRect().height,
    },
  })));
  assert(hierarchy.some(node => node.kind === 'user' && node.label === '"You"' && node.size === '15px'), JSON.stringify(hierarchy));
  assert(hierarchy.some(node => node.kind === 'assistant-step' && node.label === '"Assistant"'), JSON.stringify(hierarchy));
  assert(hierarchy.some(node => node.kind === 'turn-process' && node.label === 'none' && node.size === '13px'
    && node.border === '0px' && node.activity?.label === '"Activity"'
    && node.activity.border === '1px' && node.activity.height >= 36), JSON.stringify(hierarchy));
  await checkSettledActivity(page, '[data-chat-group-part="response"]', 'BROWSER_WEB_DONE');
  await page.click('button[aria-label="Open right sidebar"]');
  await new Promise(resolve => setTimeout(resolve, 300));
  await page.evaluate(() => {
    const button = [...document.querySelectorAll('button')].find(node => node.innerText.startsWith('Browser\n'));
    if (!button) throw new Error('Browser guide entry missing');
    button.click();
  });
  await page.waitForSelector('input[aria-label="Browser address"]');
  await page.type('input[aria-label="Browser address"]', config.site);
  await clickText('Go');
  await page.waitForFunction(url => document.body.innerText.includes(url) && !document.body.innerText.includes('Working…'), {timeout: 15000}, config.site);
  async function snapshot() {
    return page.evaluate(async () => {
      const pageId = document.querySelector('select[aria-label="Browser tabs"]').value;
      return (await fetch('/api/qode/browser', {method: 'POST', headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({action: 'snapshot', pageId})})).json();
    });
  }
  const state = await snapshot();
  assert.match(state.text, /EMBEDDED_BROWSER_FIXTURE/);
  async function clickImageAt(bounds) {
    const image = await page.$('img[alt^="Live browser"]');
    const box = await image.boundingBox();
    await page.mouse.click(box.x + (bounds.x+bounds.width/2)*box.width/1100,
      box.y + (bounds.y+bounds.height/2)*box.height/750);
    await page.waitForFunction(() => !document.body.innerText.includes('Working…'));
  }
  await clickImageAt(state.elements.find(e => e.tag === 'input').bounds);
  await page.type('input[aria-label="Text for focused browser field"]', 'TYPED');
  await clickText('Type');
  await page.waitForFunction(() => !document.body.innerText.includes('Working…'));
  await clickImageAt(state.elements.find(e => e.tag === 'button').bounds);
  assert.match((await snapshot()).text, /CLICKED_FIXTURETYPED/);
  console.log('Embedded browser panel: native tool, live frame, pointer, text input and source URL passed.');
  await page.screenshot({path: '/tmp/qode-browser-web.png'});
  // Native web text and Qode metadata both update while the provider is held open.
  await page.type('[contenteditable="true"]', 'QODE_LIVE_PROGRESS_FIXTURE');
  await page.keyboard.press('Enter');
  try {
    await page.waitForFunction(() => document.body.innerText.includes('DELAYED_BROWSER_PREFIX'), {timeout: 10000});
    await page.waitForSelector('[data-qode-task-progress="responding"]', {timeout: 10000});
    const live = await page.evaluate(() => ({text: document.body.innerText,
      progress: document.querySelector('[data-qode-task-progress]').innerText}));
    assert(!live.text.includes('DELAYED_BROWSER_SUFFIX'));
    assert.match(live.progress, /Receiving response/);
    await page.waitForFunction(() => [...document.querySelectorAll('[data-chat-group-part="reasoning"]')]
      .some(el => !el.closest('[data-step-process], [hidden]') && el.getBoundingClientRect().height > 0
        && el.innerText.includes('I will verify the source.')));
    assert.match(live.progress, /Model requests 1/);
    const layout = await page.evaluate(() => {
      const card = document.querySelector('[data-composer-card]');
      const progress = document.querySelector('[data-qode-task-progress]');
      const empty = [...document.querySelectorAll('[data-chat-flow-kind="turn-process"]')]
        .filter(element => !element.querySelector('button[data-turn-process]'));
      return {progressOutside: !card.contains(progress), progressBottom: progress.getBoundingClientRect().bottom,
        cardTop: card.getBoundingClientRect().top, cardHeight: card.getBoundingClientRect().height,
        emptyHeights: empty.map(element => element.getBoundingClientRect().height)};
    });
    assert(layout.progressOutside && layout.progressBottom <= layout.cardTop, JSON.stringify(layout));
    assert(layout.cardHeight < 160, JSON.stringify(layout));
    assert(layout.emptyHeights.every(height => height <= 1), JSON.stringify(layout));
    await page.screenshot({path: '/tmp/qode-live-progress-web.png'});
    await exerciseComposer(page);
  } finally { await fetch(config.progressControl); }
  await page.waitForFunction(() => document.body.innerText.includes('DELAYED_BROWSER_SUFFIX'), {timeout: 10000});
  await page.waitForSelector('[data-qode-task-progress="completed"]');
  assert.match(await page.$eval('[data-qode-task-progress]', element => element.innerText), /Duration (?:\d+d )?(?:\d+h )?(?:\d+m )?\d+s\b/);
  assert.doesNotMatch(await page.$eval('[data-qode-task-progress]', element => element.innerText), /Last activity/);
  console.log('Native web: partial reply and per-chat progress visible before completion.');
  await page.type('[contenteditable="true"]', 'QODE_RETRIEVAL_LOOP_FIXTURE');
  await page.keyboard.press('Enter');
  await page.waitForFunction(() => document.body.innerText.includes('RETRIEVAL_PIVOT_DONE'), {timeout: 20000});
  await page.waitForSelector('[data-qode-task-progress="completed"]');
  console.log('Native web: failed searches can pivot to fourteen productive lookups and finish.');
  await page.type('[contenteditable="true"]', 'QODE_PROVIDER_ERROR_FIXTURE');
  await page.keyboard.press('Enter');
  await page.waitForFunction(() => document.body.innerText.includes('CONTROLLED_PROVIDER_FAILURE'), {timeout: 15000});
  await page.waitForSelector('[data-qode-task-progress="failed"]', {timeout: 10000});
  await checkSettledActivity(page, '[data-chat-flow-kind="turn-error"]', 'CONTROLLED_PROVIDER_FAILURE');
  await page.reload();
  await page.waitForSelector('[data-chat-flow-kind="turn-error"]');
  await checkSettledActivity(page, '[data-chat-flow-kind="turn-error"]', 'CONTROLLED_PROVIDER_FAILURE');
  console.log('Native web: failed model request keeps activity and the error visible after reload.');
  await exerciseThreadSettings(page);
  await exerciseToolDiscovery(page);
  await exerciseGpuOffload(page);
  assert.deepEqual(errors, []);
} finally { await browser.close(); }
