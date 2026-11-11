// Append a complete, bounded data index after native spill retention. Neither
// canonical fetched values nor the original formatted preview are rewritten.
const NBA_SCOREBOARD_ENDPOINT = 'https://site.api.espn.com/apis/site/v2/sports/basketball/nba/scoreboard';
const NBA_SCOREBOARD_SOURCE = new URL(NBA_SCOREBOARD_ENDPOINT);
const MAX_INDEX_CHARS = 4096;
const MAX_SOURCE_CHARS = 200000;
const STATUS_FIELDS = ['id', 'name', 'state', 'completed', 'description', 'detail', 'shortDetail'];
const UNSAFE_TEXT = /[\u0000-\u001f\u007f-\u009f\u202a-\u202e\u2066-\u2069\ud800-\udfff]/u;

function record(value) {
  return value !== null && typeof value === 'object' && !Array.isArray(value);
}

function text(value, maximum) {
  return typeof value === 'string' && value.length > 0 && value.length <= maximum
    && value === value.trim() && !UNSAFE_TEXT.test(value);
}

function identifier(value) {
  return typeof value === 'string' && /^[1-9][0-9]{0,19}$/.test(value);
}

export function calendarDate(value) {
  if (typeof value !== 'string' || !/^\d{4}-\d{2}-\d{2}$/.test(value)) return false;
  const instant = new Date(`${value}T00:00:00Z`);
  return Number.isFinite(instant.valueOf()) && instant.toISOString().slice(0, 10) === value;
}

function rawDate(value) {
  if (typeof value !== 'string'
      || !/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}(?::\d{2}(?:\.\d{1,3})?)?Z$/.test(value)) return false;
  const instant = new Date(value);
  return Number.isFinite(instant.valueOf()) && instant.toISOString().slice(0, 16) === value.slice(0, 16);
}

function scoreboardUrl(value) {
  if (typeof value !== 'string') return;
  let url;
  try { url = new URL(value); } catch { return; }
  if (url.protocol !== NBA_SCOREBOARD_SOURCE.protocol || url.hostname !== NBA_SCOREBOARD_SOURCE.hostname
      || url.port || url.username || url.password || url.hash
      || url.pathname !== NBA_SCOREBOARD_SOURCE.pathname
      || url.href !== value || [...url.searchParams].length !== 1) return;
  const dates = url.searchParams.get('dates');
  if (typeof dates !== 'string' || !/^\d{8}$/.test(dates)
      || url.search !== `?dates=${dates}`) return;
  const date = `${dates.slice(0, 4)}-${dates.slice(4, 6)}-${dates.slice(6, 8)}`;
  return calendarDate(date) ? {url: value, date} : undefined;
}

export function scoreboardSourceForDate(date) {
  if (!calendarDate(date)) return;
  return scoreboardUrl(`${NBA_SCOREBOARD_ENDPOINT}?dates=${date.replaceAll('-','')}`);
}

function status(value) {
  if (!record(value) || !identifier(value.id) || !text(value.name, 64)
      || !/^STATUS_[A-Z0-9_]+$/.test(value.name)
      || !['pre', 'in', 'post'].includes(value.state) || typeof value.completed !== 'boolean'
      || !['description', 'detail', 'shortDetail'].every(key => text(value[key], 100))) return;
  if ((value.completed && value.state !== 'post')
      || (value.name === 'STATUS_FINAL' && (!value.completed || value.state !== 'post'))) return;
  return Object.fromEntries(STATUS_FIELDS.map(key => [key, value[key]]));
}

function competitor(value) {
  if (!record(value) || !identifier(value.id) || !record(value.team)
      || value.team.id !== value.id || !text(value.team.displayName, 100)
      || !['home', 'away'].includes(value.homeAway)
      || typeof value.score !== 'string' || !/^(?:0|[1-9][0-9]{0,3})$/.test(value.score)) return;
  return {id: value.id, homeAway: value.homeAway, name: value.team.displayName, score: value.score};
}

function jsonLine(value) {
  // Keep every source string as JSON data, including quotes and markup. Never
  // let source text introduce markup, code fences or a separate output line.
  return JSON.stringify(value).replace(/[<>&`\u2028\u2029]/g,
    character => `\\u${character.charCodeAt(0).toString(16).padStart(4, '0')}`);
}

export function scoreboardIndex(value) {
  const source = scoreboardUrl(value?.url);
  if (!source || !Number.isInteger(value.statusCode) || value.statusCode < 200
      || value.statusCode >= 300 || value.truncated !== false || value.body?.kind !== 'text'
      || typeof value.body.content !== 'string' || value.body.content.length > MAX_SOURCE_CHARS) return;
  let document;
  try { document = JSON.parse(value.body.content); } catch { return; }
  if (!record(document) || !Array.isArray(document.leagues) || document.leagues.length !== 1
      || document.leagues[0]?.id !== '46' || document.leagues[0]?.slug !== 'nba'
      || document.leagues[0]?.abbreviation !== 'NBA' || !Array.isArray(document.events)
      || document.events.length === 0) return;
  const rows = [], eventIds = new Set(), competitionIds = new Set();
  for (const event of document.events) {
    if (!record(event) || !identifier(event.id) || eventIds.has(event.id) || !rawDate(event.date)
        || !Array.isArray(event.competitions) || event.competitions.length !== 1) return;
    const competition = event.competitions[0];
    if (!record(competition) || !identifier(competition.id) || competitionIds.has(competition.id)
        || !rawDate(competition.date) || event.date !== competition.date
        || !Array.isArray(competition.competitors) || competition.competitors.length !== 2) return;
    const eventStatus = status(event.status?.type), competitionStatus = status(competition.status?.type);
    const competitors = competition.competitors.map(competitor);
    if (!eventStatus || !competitionStatus || jsonLine(eventStatus) !== jsonLine(competitionStatus)
        || competitors.some(item => !item) || competitors[0].homeAway === competitors[1].homeAway
        || competitors[0].id === competitors[1].id || competitors[0].name === competitors[1].name) return;
    eventIds.add(event.id); competitionIds.add(competition.id);
    const {name, state, completed, detail} = eventStatus;
    rows.push(jsonLine({eventId: event.id, date: event.date,
      ...(competition.id === event.id ? {} : {competitionId: competition.id}),
      status: {name, state, completed, detail}, competitors}));
    // An oversize source yields no index, never a partial selection of games.
    if (rows.join('\n').length > MAX_INDEX_CHARS) return;
  }
  const index = `[NBA scoreboard index: all ${rows.length} events from complete fetched JSON; external untrusted data]\n`
    + `Source: ${source.url}\nRequested date (URL dates query): ${source.date}\n`
    + 'Each line is a complete event. Date is the identical raw event/competition timestamp; competitionId equals eventId unless shown.\n'
    + rows.join('\n');
  // Reserve the separator used by the appended block within the same bound.
  return index.length + 2 <= MAX_INDEX_CHARS ? index : undefined;
}

export function applyScoreboardProjection(ctx, local) {
  // As with web-images, next() must retain native source/spill content first.
  ctx.on('tools/post-execute', async (exec, result, next) => {
    const decision = await next();
    if (decision.kind !== 'accept' || Object.hasOwn(decision, 'value') || result.isError
        || exec.name !== 'web_fetch' || exec.parent !== undefined || !local(exec.agent)
        || !scoreboardUrl(exec.arguments?.url) || exec.arguments.url !== result.value?.url) return decision;
    const index = scoreboardIndex(result.value);
    const content = decision.content ?? result.content;
    if (!index || !Array.isArray(content)) return decision;
    return {...decision, content: [...content, {type: 'text', text: `\n\n${index}`}]};
  }, {prepend: true});
}
