import assert from 'node:assert/strict';
import {createRequire} from 'node:module';
import {applyWebFocusProjection, focusPage} from '../scripts/deepseek_runtime/retrieval-policy/web-focus.mjs';
import {retainedSectionExcerpts, savedWebSections} from '../scripts/deepseek_runtime/retrieval-policy/web-sections.mjs';

const runtime = process.argv[2];
const web = createRequire(createRequire(runtime).resolve('@deepseek-ai/dsh-tool-web/package.json'));
const {createDocument} = createRequire(web.resolve('turndown'))('@mixmark-io/domino');
const url = 'https://example.test/library/start';
const question = 'What are the baseline calibration constants and research findings?';
const fact = 'The detailed research findings establish the baseline calibration constant at 23.014 kilograms.';
const retainedFact = 'The already visible calibration data show a baseline drift of 1.0 percent.';
const body = {kind: 'html', content: '<title>Technical research findings</title><main>'
  + '<h2><a href="method">Calibration changes</a></h2><p>' + fact + '</p>'
  + '<p>' + retainedFact + '</p>'
  + '<p>Calibration constant <script>CALIBRATION_SECRET_SCRIPT</script> is validated by the archived trial.</p>'
  + '<p hidden>HIDDEN baseline calibration contents must be omitted.</p>'
  + '<p aria-hidden="true">ARIA baseline calibration contents must be omitted.</p>'
  + '<iframe srcdoc="<p>BASELINE_FRAME</p>"></iframe>'
  + '<h2><a href="https://other.test/calibration/constants">External calibration link</a></h2>'
  + '<a href="//user:password@example.test/terms">Credential calibration link</a>'
  + '<a href="javascript:alert(1)">Script calibration link</a>'
  + '<a href="\\other.test/calibration">Backslash calibration link</a>'
  + '<p><a href="method">Repeated calibration destination</a></p>'
  + '</main>'};
const page = {url, statusCode: 200, truncated: false, body};
const native = '(Omitted 5000 bytes. Full formatted result stored at: /tmp/native-spill. Use read with offset/limit, or grep this path to search within it.)';
const output = focusPage(createDocument, page, question, retainedFact);
assert.match(output, /23\.014 kilograms/);
assert.match(output, /https:\/\/example\.test\/library\/method/);
assert.equal(output.split('https://example.test/library/method').length, 2);
for (const marker of ['CALIBRATION_SECRET_SCRIPT', 'HIDDEN', 'ARIA', 'BASELINE_FRAME', 'other.test',
  'user:password', 'alert(1)', retainedFact]) assert(!output.includes(marker), marker);
assert(output.length <= 1700);
assert.equal(focusPage(createDocument, {...page, truncated: true}, question, ''), undefined);
assert.equal(focusPage(createDocument, {url}, question, ''), undefined);
assert.equal(focusPage(createDocument, {...page, body: {...body, content: 'x'.repeat(200001)}}, question, ''), undefined);
assert.equal(focusPage(createDocument, page, 'to be or not to be', ''), undefined);
const transport = '<main>'
  + '<p>The transfer distance and travel time reflect depot separation and standard freight hours of 7 h.</p>'
  + '<p>The depot separation figures describe transfer distance, travel time and freight hours at night.</p>'
  + '<p>Morning freight hours and travel time depend on transfer distance and depot separation.</p>'
  + '<p>The access route follows Highway 34 past the loading gate and then uses the bypass road.</p>'
  + '<p>The file name cerulean orange apricot appears in the site hosting configuration.</p></main>';
const directions = focusPage(createDocument, {...page, body: {...body, content: transport}},
  'Give transfer distance, travel time, depot separation, freight hours, and the access route and highway. '
  + 'Start from https://example.test/cerulean/orange/apricot.', '');
assert.match(directions, /standard freight hours of 7 h/);
assert.match(directions, /Highway 34 past the loading gate/);
assert.doesNotMatch(directions, /cerulean orange apricot/);
const decimal = '<main><p>Consolidated service revenue reached $168.9 billion in the fiscal year. '
  + 'This sentence contains longer unrelated commentary about archive records. '.repeat(6) + '</p></main>';
assert.match(focusPage(createDocument, {...page, body: {...body, content: decimal}},
  'What was consolidated service revenue in the fiscal year?', ''), /\$168\.9 billion/);
const publicReport = '<main><p>Consolidated results (USD millions).</p><table>'
  + '<thead><tr><th>Metric</th><th>FY2025</th><th>FY2024</th></tr></thead>'
  + '<tbody><tr><th scope="row">Product revenue</th><td>281,724</td><td>245,122</td></tr></tbody></table>'
  + '<table><thead><tr><th colspan="2">Eliminations summary</th></tr>'
  + '<tr><th>Current year</th><th>Previous year</th></tr></thead>'
  + '<tr><td><p>Product revenue adjustment MARKER_992</p></td><td>32</td></tr></table></main>';
const report = focusPage(createDocument, {...page, body: {...body, content: publicReport}},
  'Give FY2025 and FY2024 product revenue figures and units.', '');
assert(report.includes('Consolidated results (USD millions). Columns Metric | FY2025 | FY2024 / Row Product revenue | 281,724 | 245,122'));
assert(!report.includes('MARKER_992'));

const hooks = new Map();
const ctx = {on(name, fn) { hooks.set(name, fn); }};
const session = {header: {}};
const captured = {name: 'web_fetch', agent: {session}};
const pre = {value: page, content: [{type: 'text', text: 'Original native renderer. ' + fact}]};
const original = {kind: 'accept', content: [{type: 'text', text: retainedFact + '\n\n' + native}]};
applyWebFocusProjection(ctx, () => true, runtime);
const emit = hooks.get('session/event');
const transform = hooks.get('tools/post-execute');
const events = kind => ({type: 'user/message', surfaceOp: 'append',
  data: {source: {kind}, content: [{type: 'text', text: question}]}});
emit(session, {type: 'turn/start'});
emit(session, events('runtime-context'));
assert.equal(await transform(captured, pre, async () => original), original);
const segmenter = new Intl.Segmenter('en', {granularity: 'sentence'});
const introductions = [
  'The northern site recorded a small increase in runoff.',
  'The southern site recorded a measurable decrease in runoff.',
  'The eastern site reported stable conditions over the year.',
];
const formatted = ['Native page header', 'padding '.repeat(6700), '```text', '# Fenced example', '```',
  '    # Indented example', ...introductions.flatMap((text, i) => ['## Site ' + i, '', text + ' Later details follow.'])].join('\n');
const outline = savedWebSections(formatted, segmenter);
const outlineBlock = {type: 'text', text: '\n\n' + outline};
assert.deepEqual(retainedSectionExcerpts(outlineBlock), introductions);
const records = outline.split('\n').slice(1).map(line => JSON.parse(line));
for (const row of records) assert.equal(formatted.split('\n')[row.offset - 1], '## ' + row.heading);
assert.equal(savedWebSections('## Short page', segmenter), undefined);
assert.equal(savedWebSections('large '.repeat(130000), segmenter), undefined);
assert.deepEqual(retainedSectionExcerpts({...outlineBlock, text: outlineBlock.text + '\ninvalid'}), []);
assert.deepEqual(retainedSectionExcerpts({...outlineBlock, text: outlineBlock.text.replace('"offset":', '"unknown":')}), []);
const many = savedWebSections(formatted + Array.from({length: 80},
  (_, i) => '\n## Extra ' + i + '\n' + 'word '.repeat(100)).join(''), segmenter);
assert(many.length <= 4600 && many.split('\n').length <= 25);
const large = {...pre, content: [{type: 'text', text: formatted}]};
assert.equal((await transform(captured, large, async () => original)).content.some(b => b.text.includes(outline)), false);
emit(session, {type: 'user/message', surfaceOp: 'append', data: {source: {kind: 'user'},
  content: [{type: 'text', text: 'Compare the findings across all three reports and cite each source.'}]}});
const projected = await transform(captured, large, async () => original);
assert.deepEqual(projected.content.at(-1), outlineBlock);
assert.equal(projected.content[0], original.content[0]);
for (const value of [{...page, truncated: true}, {...page, statusCode: 404}]) {
  const decision = await transform(captured, {...large, value}, async () => original);
  assert(!decision.content.some(b => b.text.includes(outline)));
}
emit(session, {type: 'turn/start'});
emit(session, events('user'));
const added = await transform(captured, pre, async () => original);
assert(added.content.at(-1).text.includes(fact));
assert.equal(added.content[0], original.content[0]);
assert.equal(pre.value, page);
for (const decision of [{kind: 'deny'}, {...original, value: page}]) {
  assert.equal(await transform(captured, pre, async () => decision), decision);
}
for (const result of [{...pre, isError: true}, {...pre, value: {...page, statusCode: 404}},
  {...pre, content: [{type: 'text', text: '[HTML content omitted: unable to convert safely.]'}]}]) {
  assert.equal(await transform(captured, result, async () => original), original);
}
assert.equal(await transform({...captured, parent: 'nested'}, pre, async () => original), original);
assert.equal(await transform({name: 'web_fetch', agent: {session: {header: {}}}}, pre, async () => original), original);
emit(session, {type: 'turn/end'});
assert.equal(await transform(captured, pre, async () => original), original);
emit(session, {type: 'turn/start'});
emit(session, {type: 'user/message', surfaceOp: 'append',
  data: {source: {kind: 'user'}, content: [{type: 'text', text: 'Who wrote Macbeth?'}]}});
assert.equal(await transform(captured, pre, async () => original), original);
assert(!(await transform(captured, large, async () => original)).content.some(b => b.text.includes(outline)));
