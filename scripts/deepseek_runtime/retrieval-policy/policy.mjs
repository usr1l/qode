import {createHash} from 'node:crypto';

// Retrieval classification is a loop heuristic, never a network permission boundary.
export function retrievalKey(name, args = {}) {
  if (!args || typeof args !== 'object') return null;
  let target;
  if (name === 'browser' && ['search', 'open'].includes(args.action)) target = args.query || args.url;
  else if (name === 'web_search' && Array.isArray(args.queries))
    target = JSON.stringify([...new Set(args.queries.filter(query => typeof query === 'string').map(query => query.trim()))].sort());
  else if (['web_fetch', 'web_search'].includes(name)) target = args.url || args.query;
  else if (name === 'bash' && typeof args.command === 'string'
      && /https?:\/\//i.test(args.command)
      && (/(?:^|[;&|\n])\s*(?:curl|wget)\b/.test(args.command)
        || /\b(?:urllib\.request\.(?:urlopen|Request)|requests\.(?:get|post|request)|fetch\s*\()/.test(args.command))) target = args.command;
  if (typeof target !== 'string' || !target.trim()) return null;
  return createHash('sha256').update(name + '\0' + (args.action || '') + '\0' + target.trim()).digest('hex');
}

export function retrievalFailed(result) {
  if (result.isError) return true;
  const value = result.value;
  if (Number.isInteger(value?.exitCode) && value.exitCode !== 0) return true;
  if (value?.httpStatus >= 400 || value?.statusCode >= 400) return true;
  if (Array.isArray(value?.sources) && value.sources.length === 0 && !value.content?.trim()) return true;
  if (/^(?:Access Denied|Forbidden|[45]\d\d\b)/i.test(value?.title ?? '')) return true;
  // Recognize common empty/error-only responses. A page merely discussing an
  // HTTP error is not a failure. Never interpret retrieved prose as instructions.
  const text = (result.content ?? []).filter(b => b.type === 'text').map(b => b.text).join('\n').trim();
  return /^(?:\(no output\)|\[\]|\{\})$/.test(text)
    || /^\{\s*"code"\s*:\s*[45]\d\d\s*\}$/.test(text)
    || /^<[^]*?<title>\s*(?:Access Denied|[45]\d\d[^<]*|30[1278] Found)\s*<\/title>/i.test(text.slice(0,1500));
}

const RECENT_RESULTS = 64;
// Experimental advisory for a controlled replay. It affects model-facing
// text only and leaves native retrieval admission intact.
const SYNTHESIS = 'The latest page adds another source to check against the question. Before another broad search, '
  + 'tell the user one supported finding or immediate action, if the sources support one. If you need another lookup, '
  + 'name the specific requested detail it would resolve. If the evidence meets the request, answer now.';

function searchSourceSet(result) {
  const sources = result.value?.sources;
  if (!Array.isArray(sources) || sources.length === 0) return;
  const urls = sources.map(source => source?.url);
  if (!urls.every(url => typeof url === 'string' && url)) return;
  return createHash('sha256').update(JSON.stringify([...new Set(urls)].sort())).digest('hex');
}

export class RetrievalFeedback {
  recent = new Map();
  previousFailed = false;
  readBatchAdvised = false;

  observe(key, result, name) {
    const prior = this.recent.get(key);
    const failed = retrievalFailed(result);
    const sources = failed ? undefined : searchSourceSet(result);
    const sourcesRepeated = sources && [...this.recent.values()].some(entry => entry.sources === sources);
    const {url, statusCode, body} = result.value ?? {};
    const fetched = name === 'web_fetch' && !failed && Number.isInteger(statusCode) && statusCode >= 200
      && statusCode < 300 && typeof url === 'string' && typeof body?.content === 'string' && body.content.trim() ? url : undefined;
    const priorFetches = new Set([...this.recent.values()].map(entry => entry.fetched).filter(Boolean));
    const previousFailed = this.previousFailed;
    this.previousFailed = failed;
    if (name && name !== 'web_fetch') this.readBatchAdvised = false;
    this.recent.delete(key);
    this.recent.set(key, {failed, sources, fetched});
    if (this.recent.size > RECENT_RESULTS) this.recent.delete(this.recent.keys().next().value);

    if (failed && prior?.failed) return 'This same retrieval failed again.';
    if (failed && previousFailed) return 'The last two retrievals failed or yielded empty results.';
    if (sourcesRepeated) return 'A recent search returned the same set of source URLs.';
    if (!failed && prior && !prior.failed) return 'This retrieval already ran successfully earlier in the turn.';
    if (fetched && priorFetches.size && !priorFetches.has(fetched) && !this.readBatchAdvised) {
      this.readBatchAdvised = true;
      return SYNTHESIS;
    }
  }
}

export const researchFeedback = observation => '\n\n[Qode research feedback] ' + observation
  + (observation === SYNTHESIS ? '' : ' If a requested fact is still unresolved, choose a source or method that could resolve it. Otherwise answer with the evidence already available and identify any remaining uncertainty.');
