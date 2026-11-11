import assert from 'node:assert/strict';
import {readFile} from 'node:fs/promises';
import {createHash} from 'node:crypto';
import {applyScoreboardProjection, scoreboardIndex} from '../scripts/deepseek_runtime/retrieval-policy/scoreboards.mjs';

const URL = 'https://site.api.espn.com/apis/site/v2/sports/basketball/nba/scoreboard?dates=20261108';
// Public scoreboard facts copied independently from the frozen official ESPN
// November 8, 2026 snapshot. UTC November 9 events retain their raw dates.
const GOLDEN = [
  ['401909945', '2026-11-08T20:30Z', '20', 'Philadelphia 76ers', '127', '4', 'Chicago Bulls', '121'],
  ['401909946', '2026-11-08T23:00Z', '13', 'Los Angeles Lakers', '121', '8', 'Detroit Pistons', '116'],
  ['401909947', '2026-11-09T00:00Z', '26', 'Utah Jazz', '100', '16', 'Minnesota Timberwolves', '115'],
  ['401909948', '2026-11-09T00:30Z', '17', 'Brooklyn Nets', '93', '6', 'Dallas Mavericks', '130'],
  ['401909949', '2026-11-09T01:00Z', '2', 'Boston Celtics', '117', '15', 'Milwaukee Bucks', '97'],
  ['401909950', '2026-11-09T02:00Z', '3', 'New Orleans Pelicans', '123', '12', 'LA Clippers', '139'],
  ['401909951', '2026-11-09T02:00Z', '14', 'Miami Heat', '114', '23', 'Sacramento Kings', '108'],
];
const FINAL = {id: '3', name: 'STATUS_FINAL', state: 'post', completed: true,
  description: 'Final', detail: 'Final', shortDetail: 'Final'};
function fixture() {
  return {leagues: [{id: '46', slug: 'nba', abbreviation: 'NBA'}], events: GOLDEN.map(row => ({
    id: row[0], date: row[1], status: {type: {...FINAL}}, competitions: [{id: row[0], date: row[1],
      status: {type: {...FINAL}}, competitors: [
        {id: row[5], homeAway: 'home', team: {id: row[5], displayName: row[6]}, score: row[7]},
        {id: row[2], homeAway: 'away', team: {id: row[2], displayName: row[3]}, score: row[4]},
      ]}],
  }))};
}
function value(document = fixture()) {
  return {url: URL, statusCode: 200, truncated: false, body: {kind: 'text', content: JSON.stringify(document)}};
}
function indexRows(index) { return index.split('\n').filter(line => line.startsWith('{')).map(JSON.parse); }
function verifySeven(index) {
  assert.equal(typeof index, 'string'); assert.ok(index.length <= 4096);
  assert.ok(index.includes(`Source: ${URL}`));
  assert.ok(index.includes('Requested date (URL dates query): 2026-11-08'));
  const rows = indexRows(index); assert.equal(rows.length, 7);
  assert.deepEqual(rows.map(row => {
    const away = row.competitors.find(team => team.homeAway === 'away');
    const home = row.competitors.find(team => team.homeAway === 'home');
    assert.equal(row.competitionId ?? row.eventId, row.eventId);
    assert.deepEqual(row.status, {name: FINAL.name, state: FINAL.state, completed: FINAL.completed, detail: FINAL.detail});
    return [row.eventId, row.date, away.id, away.name, away.score, home.id, home.name, home.score];
  }), GOLDEN);
  assert.equal(rows[3].competitors.find(team => team.homeAway === 'away').name, 'Brooklyn Nets');
}
verifySeven(scoreboardIndex(value()));

// Reject a whole source, including malformed rows in the middle or at the end.
const mutations = [
  x => { x.events[3].competitions[0].competitors.pop(); },
  x => { x.events[6].competitions[0].competitors[0].score = 108; },
  x => { x.events[1].competitions[0].competitors[1].score = '-1'; },
  x => { x.events[0].competitions[0].competitors[1].score = '1e2'; },
  x => { x.events[0].competitions[0].competitors[1].score = ' 127'; },
  x => { x.events[0].competitions[0].competitors[1].score = '01'; },
  x => { x.events[0].competitions[0].competitors[1].score = null; },
  x => { x.events[2].date = '2026-02-30T00:00Z'; },
  x => { x.events[2].date = '2026-11-09T25:00Z'; },
  x => { x.events[2].date = '2026-11-09T00:00+00:00'; },
  x => { x.events[2].competitions[0].date = '2026-11-10T00:00Z'; },
  x => { x.events[2].competitions[0].date = '2026-11-09T00:00:00Z'; },
  x => { x.events[2].competitions[0].competitors[0].homeAway = 'away'; },
  x => { x.events[2].competitions[0].competitors[0].team.id = '999'; },
  x => { x.events[2].competitions[0].competitors[0].team.displayName = 'Unsafe\nname'; },
  x => { x.events[2].competitions[0].competitors[0].team.displayName = 'Unsafe\u001bname'; },
  x => { x.events[2].competitions[0].competitors[0].team.displayName = 'Unsafe\u202ename'; },
  x => { x.events[2].competitions[0].competitors[0].team.displayName = 'Unsafe\ud800name'; },
  x => { x.events[3].status.type.description = 'Other'; },
  x => { delete x.events[3].status.type.completed; },
  x => { x.events[3].status.type.completed = 'true'; },
  x => { x.events[3].status.type.completed = false; x.events[3].competitions[0].status.type.completed = false; },
  x => { x.events[3].competitions.push(structuredClone(x.events[3].competitions[0])); },
  x => { x.events[3].id = x.events[0].id; },
  x => { x.events[3].competitions[0].id = x.events[0].competitions[0].id; },
  x => { x.leagues[0].slug = 'wnba'; },
  x => { x.leagues.push({...x.leagues[0]}); },
  x => { x.events = []; },
  x => { x.events = {}; },
  x => { delete x.events[6].competitions; },
  x => { x.events = x.events.concat(structuredClone(x.events).map((event, i) => {
    event.id = String(500000000 + i); event.competitions[0].id = event.id; return event;
  })); },
];
for (const mutate of mutations) { const document = fixture(); mutate(document); assert.equal(scoreboardIndex(value(document)), undefined); }
for (const patch of [
  {truncated: true}, {truncated: undefined}, {statusCode: 404}, {statusCode: 200.1},
  {body: {kind: 'html', content: JSON.stringify(fixture())}},
  {body: {kind: 'text', content: '{"events":['}},
  {body: {kind: 'text', content: JSON.stringify(fixture()) + 'x'.repeat(200000)}},
]) assert.equal(scoreboardIndex({...value(), ...patch}), undefined);
for (const url of [
  URL.replace('https:', 'http:'), URL.replace('site.api.espn.com', 'evil.example'),
  URL.replace('site.api.espn.com', 'site.api.espn.com.evil.example'),
  URL.replace('site.api.espn.com', 'user:password@site.api.espn.com'),
  URL.replace('site.api.espn.com', 'site.api.espn.com:444'),
  URL.replace('/nba/', '/wnba/'), URL.replace('20261108', '20260230'),
  URL.replace('20261108', '2026118'), URL + '&dates=20261109', URL + '&limit=7', URL + '#fragment',
  URL.replace('dates=2', 'dates=%32'), URL.replace('site.api.espn.com', 'SITE.API.ESPN.COM'),
]) assert.equal(scoreboardIndex({...value(), url}), undefined, url);
assert.equal(scoreboardIndex(undefined), undefined);
const scheduled = fixture(); scheduled.events = scheduled.events.slice(0, 1);
const pending = {id: '1', name: 'STATUS_SCHEDULED', state: 'pre', completed: false,
  description: 'Scheduled', detail: '11/8 - 3:30 PM EST', shortDetail: '11/8 - 3:30 PM EST'};
scheduled.events[0].status.type = pending;
scheduled.events[0].competitions[0].status.type = {...pending};
scheduled.events[0].competitions[0].competitors.forEach(team => { team.score = '0'; });
assert.deepEqual(indexRows(scoreboardIndex(value(scheduled)))[0].status,
  {name: pending.name, state: pending.state, completed: pending.completed, detail: pending.detail});
const differentId = fixture(); differentId.events[0].competitions[0].id = '999999999';
assert.equal(indexRows(scoreboardIndex(value(differentId)))[0].competitionId, '999999999');

// Source strings remain data after escaping; markup never becomes a new block.
const escaped = fixture(); escaped.events = escaped.events.slice(0, 1);
const unusual = 'A "quote" | <tag> & ```'; escaped.events[0].competitions[0].competitors[0].team.displayName = unusual;
const escapedIndex = scoreboardIndex(value(escaped));
assert.equal(indexRows(escapedIndex)[0].competitors[0].name, unusual);
assert.ok(!escapedIndex.includes('<tag>')); assert.ok(!escapedIndex.includes('```'));

function frozen(value) {
  if (value && typeof value === 'object') { Object.values(value).forEach(frozen); Object.freeze(value); }
  return value;
}
function handler(local = () => true) {
  let registered;
  const ctx = {on(name, callback, options) {
    assert.equal(name, 'tools/post-execute'); assert.deepEqual(options, {prepend: true}); registered = callback;
  }};
  applyScoreboardProjection(ctx, local); return registered;
}
const agent = {surface: 'terminal'};
const exec = {name: 'web_fetch', agent, arguments: {url: URL}};
for (const surface of ['terminal', 'web']) {
  const original = frozen({value: value(), content: [{type: 'text', text: 'Full original formatted source'}]});
  const preview = frozen([{type: 'text', text: 'Native head, omitted middle, native tail and spill path'},
    {type: 'image', attachment: {attachmentId: 'opaque-native-image'}}]);
  const decision = frozen({kind: 'accept', content: preview, nativeField: 'preserved'});
  let nextCalls = 0;
  const projected = await handler(observed => observed === agent)(
    {...exec, agent: Object.assign(agent, {surface})}, original, async () => { nextCalls++; return decision; });
  assert.equal(nextCalls, 1); assert.equal(projected.nativeField, decision.nativeField);
  assert.equal(projected.content.length, preview.length + 1);
  assert.ok(projected.content.at(-1).text.length <= 4096);
  preview.forEach((block, i) => assert.equal(projected.content[i], block));
  assert.equal(original.content[0].text, 'Full original formatted source');
  verifySeven(projected.content.at(-1).text.trimStart());
}
const original = frozen({value: value(), content: [{type: 'text', text: 'Unchanged canonical rendering'}]});
const fallback = frozen({kind: 'accept'});
const fallbackResult = await handler()(exec, original, async () => fallback);
assert.equal(fallbackResult.content[0], original.content[0]);
for (const [execution, result, decision, local] of [
  [{...exec, name: 'read'}, original, fallback, () => true],
  [{...exec, parent: {}}, original, fallback, () => true],
  [exec, original, fallback, () => false],
  [exec, {...original, isError: true}, fallback, () => true],
  [exec, original, {kind: 'deny'}, () => true],
  [exec, original, {kind: 'accept', value: undefined}, () => true],
  [exec, {...original, value: {...value(), truncated: true}}, fallback, () => true],
  [{...exec, arguments: {url: URL.replace('20261108', '20261109')}}, original, fallback, () => true],
]) assert.equal(await handler(local)(execution, result, async () => decision), decision);
await assert.rejects(handler()(exec, original, async () => { throw new Error('native permission rejected'); }), /native permission rejected/);

// Optional read-only validation of a separately captured complete official body.
// Default discovery never requires private evidence or fetches the Internet.
if (process.argv[2] === '--source') {
  assert.equal(process.argv.length, 4);
  const body = await readFile(process.argv[3], 'utf8');
  verifySeven(scoreboardIndex({...value(), body: {kind: 'text', content: body}}));
  console.log(`captured source sha256 ${createHash('sha256').update(body).digest('hex')}`);
}
console.log('scoreboard projection checks passed');
if (process.argv[2] === '--emit-fixture') console.log(JSON.stringify(fixture()));
