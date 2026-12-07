// Infer a bounded source candidate from explicit NBA query or ESPN route intent.
// Native search, permissions, canonical values and spill retention stay intact.
import {calendarDate,scoreboardSourceForDate} from './scoreboards.mjs';

export const LABEL = 'Official ESPN dated-scoreboard JSON endpoint candidate inferred from query; not a search-engine hit; not fetched; scores require fetching';
export const MAX_APPEND_CHARS = 512;
const MONTHS = ['january','february','march','april','may','june','july','august','september','october','november','december'];
const DAYS = ['sunday','monday','tuesday','wednesday','thursday','friday','saturday'];
const monthPattern = MONTHS.map(value => value.length > 3 ? `${value.slice(0,3)}(?:${value.slice(3)})?` : value).join('|');
const englishDatePattern = new RegExp(`\\b(${monthPattern}) +([1-9]|[12][0-9]|3[01]),? +([0-9]{4})\\b`, 'gi');
const isoDatePattern = /\b[0-9]{4}-[0-9]{2}-[0-9]{2}\b/g;
const weekdayPattern = new RegExp(`\\b(${DAYS.join('|')})\\b`, 'gi');
const SCORE_TERMS = new Set(['score', 'scores', 'scoreboard', 'result', 'results']);
const BENIGN_TOKENS = new Set([...SCORE_TERMS, 'nba', 'game', 'games', 'final',
  'official', 'all', 'for', 'on', 'and', 'played', 'espn', 'api', 'endpoint']);

function record(value) {
  return value !== null && typeof value === 'object' && !Array.isArray(value);
}

export function queryDate(query) {
  if (typeof query !== 'string' || query.length > 180 || query !== query.trim()
      || /[^\x20-\x7e]/.test(query)) return;
  const englishDates = [...query.matchAll(englishDatePattern)];
  const isoDates = [...query.matchAll(isoDatePattern)];
  if (englishDates.length + isoDates.length !== 1) return;
  const match = englishDates[0] ?? isoDates[0];
  const month = englishDates.length
    ? MONTHS.findIndex(value => value.startsWith(match[1].toLowerCase())) + 1 : undefined;
  const date = englishDates.length
    ? `${match[3]}-${String(month).padStart(2,'0')}-${match[2].padStart(2,'0')}` : match[0];
  // Recognize only the supported modern NBA schedule-date range.
  const year = Number(date.slice(0,4));
  if (year < 1946 || year > 2099) return;
  if (!calendarDate(date)) return;
  const instant = new Date(`${date}T00:00:00Z`);
  let remainder = query.slice(0,match.index) + ' ' + query.slice(match.index+match[0].length);
  const weekdays = [...remainder.matchAll(weekdayPattern)];
  if (weekdays.length > 1 || (weekdays.length === 1
      && DAYS[instant.getUTCDay()] !== weekdays[0][1].toLowerCase())) return;
  if (weekdays.length) remainder = remainder.replace(weekdayPattern,' ');
  if (/[^A-Za-z ]/.test(remainder)) return;
  const tokens = remainder.toLowerCase().split(/ +/).filter(Boolean);
  if (tokens.some(value => !BENIGN_TOKENS.has(value)) || tokens.filter(value => value==='nba').length !== 1
      || !tokens.some(value => SCORE_TERMS.has(value))) return;
  return date;
}

export function candidateForQueries(queries) {
  if (!Array.isArray(queries) || queries.length < 1 || queries.length > 3) return;
  const dates = queries.map(queryDate);
  if (dates.some(value => !value) || new Set(dates).size !== 1) return;
  return sourceCandidate(dates[0], LABEL);
}

export function candidateForEspnRoute(url) {
  if (typeof url !== 'string') return;
  const page = /^https:\/\/www\.espn\.com\/nba\/(?:scoreboard|boxscore)\/_\/date\/(\d{8}|\d{4}-\d{2}-\d{2})(?:\/scoreboard|\/)?$/.exec(url);
  const api = /^https:\/\/site\.api\.espn\.com\/apis\/site\/v2\/sports\/basketball\/nba\/scoreboard\?date=(\d{8}|\d{4}-\d{2}-\d{2})$/.exec(url);
  const date = (page ?? api)?.[1];
  if (!date) return;
  const requestedDate = date.length === 8 ? `${date.slice(0,4)}-${date.slice(4,6)}-${date.slice(6,8)}` : date;
  return sourceCandidate(requestedDate,
    'ESPN dated-scoreboard JSON endpoint candidate for the date in the requested URL. Fetch it to verify scores or the complete game count.');
}

function sourceCandidate(requestedDate, label) {
  const source=scoreboardSourceForDate(requestedDate);
  if (!source) return;
  const value = {kind:'inferred-endpoint-candidate', candidateUrl:source.url,
    requestedDate, fetched:false};
  const text = `\n\n[${label}]\n${JSON.stringify(value)}`;
  return text.length <= MAX_APPEND_CHARS ? {value,text} : undefined;
}

export function applyScoreboardSourceAppend(ctx, local, onlyAgent) {
  ctx.on('tools/post-execute', async (exec,result,next) => {
    // Let native formatting, spill retention and other policies finish first.
    const decision = await next();
    if (decision?.kind !== 'accept' || Object.hasOwn(decision,'value')
        || exec.parent !== undefined || !local(exec.agent)
        || (onlyAgent !== undefined && exec.agent !== onlyAgent)) return decision;
    const fromSearch = exec.name === 'web_search' && !result.isError
      && record(result.value) && Array.isArray(result.value.sources)
      && typeof result.value.truncated === 'boolean';
    const candidate = fromSearch ? candidateForQueries(exec.arguments?.queries)
      : exec.name === 'web_fetch' ? candidateForEspnRoute(exec.arguments?.url) : undefined;
    const content = decision.content ?? result.content;
    if (!candidate || !Array.isArray(content)) return decision;
    return {...decision,content:[...content,{type:'text',text:candidate.text}]};
  }, {prepend:true});
}

export function applyScoreboardSourceProjection(ctx, local) {
  const installed=new WeakSet();
  // Preset spill policies mount after host plugins. Register once on the
  // agent's existing first pre-step, with native handlers fully installed.
  ctx.on('agent/pre-step',(request,next)=>{
    const agent=request.agent;
    if(local(agent)&&!installed.has(agent)){
      if(typeof agent.ctx?.on!=='function')throw Error('Native agent context is required');
      applyScoreboardSourceAppend(agent.ctx,local,agent);
      installed.add(agent);
    }
    return next();
  },{prepend:true});
}
