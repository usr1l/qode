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

const textResult = result => (result.content ?? []).filter(block => block.type === 'text')
  .map(block => block.text).join('\n').trim();

// An empty shell search of a saved web result says nothing about the source.
// This produces a fixed hint. It never opens a path supplied in a shell command.
export function savedPageSearchFeedback(name, args, result) {
  const command = args?.command;
  if (result.isError || name !== 'bash' || typeof command !== 'string' || !/(?:^|[|;&\n])\s*(?:grep|rg)\s/.test(command)
      || !/dsh-spill-[^\s"']+[\\/]session-[\da-f]+[\\/][\da-f]+-web_fetch\.txt\b/i.test(command)) return;
  const text = textResult(result);
  if (!text || text === '(no output)' || /^(?:\[stderr\]\s*)?(?:grep|rg):[^\n]*No such file or directory/i.test(text))
    return 'This shell search returned no source passage. To inspect the saved page, call the native read tool '
      + 'with file_path copied from the web_fetch result, offset and limit. Check the passage before drawing a conclusion about missing information.';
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
  const text = textResult(result);
  return /^(?:\(no output\)|\[\]|\{\})$/.test(text)
    || /^\{\s*"code"\s*:\s*[45]\d\d\s*\}$/.test(text)
    || /^<[^]*?<title>\s*(?:Access Denied|[45]\d\d[^<]*|30[1278] Found)\s*<\/title>/i.test(text.slice(0,1500));
}

const RECENT_RESULTS = 64;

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

  observe(key, result) {
    const prior = this.recent.get(key);
    const failed = retrievalFailed(result);
    const sources = failed ? undefined : searchSourceSet(result);
    const sourcesRepeated = sources && [...this.recent.values()].some(entry => entry.sources === sources);
    const previousFailed = this.previousFailed;
    this.previousFailed = failed;
    this.recent.delete(key);
    this.recent.set(key, {failed, sources});
    if (this.recent.size > RECENT_RESULTS) this.recent.delete(this.recent.keys().next().value);

    if (failed && prior?.failed) return 'This same retrieval failed again.';
    if (failed && previousFailed) return 'The last two retrievals failed or yielded empty results.';
    if (sourcesRepeated) return 'A recent search returned the same set of source URLs.';
    if (!failed && prior && !prior.failed) return 'This retrieval already ran successfully earlier in the turn.';
  }
}

export const researchFeedback = observation => '\n\n[Qode research feedback] ' + observation
  + ' If a requested fact is still unresolved, choose a source or method that could resolve it. Otherwise answer with the evidence already available and identify any remaining uncertainty.';
