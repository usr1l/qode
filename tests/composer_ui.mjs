// Rendered native layouts, with a held-open controlled provider and private profile.
import assert from 'node:assert/strict';

export async function exerciseComposer(page) {
  const originalViewport = page.viewport();
  const draft = 'UNSENT_COMPOSER_DRAFT';
  const opaque = selector => page.$eval(selector, element => {
    const canvas = document.createElement('canvas'), paint = canvas.getContext('2d');
    paint.fillStyle = getComputedStyle(element).backgroundColor;
    paint.fillRect(0, 0, 1, 1);
    return paint.getImageData(0, 0, 1, 1).data[3] === 255;
  });
  async function geometry() {
    return page.evaluate(() => {
      const card = document.querySelector('[data-composer-card]');
      const bounds = card.getBoundingClientRect();
      const progress = document.querySelector('[data-qode-task-progress]').getBoundingClientRect();
      const controls = [...card.querySelectorAll('button, summary')].filter(element =>
        element.getBoundingClientRect().width > 0 && !element.closest('.qode-model-popover'));
      const boxes = controls.map(element => {
        const rect = element.getBoundingClientRect();
        const hit = document.elementFromPoint(rect.x + rect.width / 2, rect.y + rect.height / 2);
        return {label: element.getAttribute('aria-label'), left: rect.left, right: rect.right, top: rect.top,
          bottom: rect.bottom, width: rect.width, height: rect.height, reachable: element.contains(hit)};
      });
      return {left: bounds.left, right: bounds.right, height: bounds.height, viewport: innerWidth,
        progressLeft: progress.left, progressRight: progress.right, progressBottom: progress.bottom,
        cardTop: bounds.top, boxes, documentWidth: document.documentElement.scrollWidth};
    });
  }
  function check(layout) {
    assert(Math.abs(layout.progressLeft - layout.left) <= 1 && Math.abs(layout.progressRight - layout.right) <= 1,
      'Progress and composer edges differ: ' + JSON.stringify(layout));
    assert(layout.progressBottom <= layout.cardTop && layout.height < 160, JSON.stringify(layout));
    assert(layout.documentWidth <= layout.viewport, 'Horizontal page overflow: ' + JSON.stringify(layout));
    assert(layout.boxes.length >= 3, 'Missing native action, model or settings control: ' + JSON.stringify(layout));
    for (const box of layout.boxes) {
      assert(box.reachable && box.width >= 24 && box.height >= 28 && box.left >= layout.left
        && box.right <= layout.right, 'Unreachable/clipped control: ' + JSON.stringify(layout));
    }
    for (let i = 0; i < layout.boxes.length; i++) for (const other of layout.boxes.slice(i + 1)) {
      const box = layout.boxes[i];
      assert(box.right <= other.left || other.right <= box.left || box.bottom <= other.top || other.bottom <= box.top,
        'Controls overlap: ' + JSON.stringify(layout));
    }
  }
  await page.type('[contenteditable="true"]', draft);
  try {
    check(await geometry()); // Sidebars open, narrow conversation column.
    await page.click('button[aria-label="Collapse right sidebar"]');
    for (const scheme of ['dark', 'light']) {
      await page.emulateMediaFeatures([{name: 'prefers-color-scheme', value: scheme}]);
      await page.waitForFunction(value => document.documentElement.style.colorScheme === value, {}, scheme);
      for (const width of [1000, 390]) {
        await page.setViewport({width, height: 760});
        // Let native layout observers and sidebar transitions settle.
        await new Promise(resolve => setTimeout(resolve, 250));
        check(await geometry());
        await page.click('button[aria-label="Chat settings"]');
        const dialog = '[role="dialog"][aria-label="Chat settings"]';
        await page.waitForSelector(dialog + ' select', {visible: true});
        assert(await opaque(dialog), 'Settings background lets conversation text show through');
        assert(await page.$eval(dialog, element => {
          const rect = element.getBoundingClientRect();
          return rect.left >= 0 && rect.right <= innerWidth && rect.top >= 0 && rect.bottom <= innerHeight;
        }), 'Settings popover escaped the viewport');
        await page.screenshot({path: `/tmp/qode-composer-${scheme}-${width}.png`});
        await page.keyboard.press('Escape');
        await page.waitForSelector(dialog, {hidden: true});
        await page.screenshot({path: `/tmp/qode-composer-${scheme}-${width}-closed.png`});
        assert.equal(await page.$eval('[contenteditable="true"]', element => element.innerText), draft);
        await page.click('.qode-model-menu > summary');
        assert(await opaque('.qode-model-popover'), 'Model background lets conversation text show through');
        assert(await page.$eval('.qode-model-popover', element => {
          const rect = element.getBoundingClientRect();
          return rect.left >= 0 && rect.right <= innerWidth && rect.top >= 0;
        }), 'Model popover escaped the viewport');
        await page.keyboard.press('Escape');
        assert.equal(await page.$eval('.qode-model-menu', element => element.open), false);
      }
    }
    // Display-only status fixtures must not load, select or mutate a model.
    await page.setViewport({width: 1000, height: 760});
    await page.evaluate(() => {
      window.__qodeComposerFetch = window.fetch;
      window.__qodeComposerStatus = 'none';
      window.fetch = (...args) => args[0] === '/api/qode/model-state' ? Promise.resolve(Response.json({
        status: window.__qodeComposerStatus, model: null, models: [],
        message: 'No model loaded. Use /models in the terminal to load a model.',
      })) : window.__qodeComposerFetch(...args);
    });
    await page.waitForFunction(() => document.querySelector('.qode-model-menu > summary').innerText === 'No model loaded');
    check(await geometry());
    await page.click('.qode-model-menu > summary');
    assert.match(await page.$eval('.qode-model-popover', element => element.innerText), /Use \/models/);
    await page.keyboard.press('Escape');
    await page.evaluate(() => { window.__qodeComposerStatus = 'unavailable'; });
    await page.waitForFunction(() => document.querySelector('.qode-model-menu > summary').innerText === 'Model unavailable');
    check(await geometry());
    console.log('Composer: aligned progress, reachable controls, no overlap, responsive popovers and retained drafts in light/dark layouts.');
  } catch (error) {
    await page.screenshot({path: '/tmp/qode-composer-failure.png'});
    console.log('Composer failure:', error.message, await geometry());
    throw error;
  } finally {
    await page.evaluate(() => {
      if (window.__qodeComposerFetch) {
        window.fetch = window.__qodeComposerFetch;
        delete window.__qodeComposerFetch; delete window.__qodeComposerStatus;
      }
    });
    await page.setViewport(originalViewport);
    await page.emulateMediaFeatures([]);
    await page.focus('[contenteditable="true"]');
    await page.keyboard.down('Control'); await page.keyboard.press('a'); await page.keyboard.up('Control');
    await page.keyboard.press('Backspace');
    await page.evaluate(() => document.querySelector('button[aria-label="Open right sidebar"]')?.click());
  }
}
