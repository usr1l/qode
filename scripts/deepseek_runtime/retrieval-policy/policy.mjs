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

// Recognize the observed foreground search forms only. This is an advisory
// classifier, and never parses arbitrary shell, executes commands or grants access.
const file = String.raw`[\w./][\w./*+-]*`;
const directory = String.raw`[\w./][\w./+-]*`;
const pattern = String.raw`(?:"(?:[\w .,:;?^|()\[\]{}*+/=-]|\\\|)+"|'[^'\r\n]+')`;
const search = new RegExp(
  String.raw`^(?:cd[ \t]+(${directory})[ \t]*&&[ \t]*)?` +
  String.raw`(grep|rg)[ \t]+(-[iln]+|-rn)[ \t]+(${pattern})[ \t]+(${file})` +
  String.raw`(?:[ \t]*\|[ \t]*grep[ \t]+-i[ \t]+(${pattern}))?` +
  String.raw`(?:[ \t]*\|[ \t]*head[ \t]+-(?:n[ \t]+)?([1-9]\d*))?$`
);

function digest(value) {
  return createHash('sha256').update(JSON.stringify(value)).digest('hex');
}

function record(scope, selector, evidence, empty) {
  return {key: digest([scope, selector]), scope: digest(scope), evidence: digest(evidence), empty};
}

function localSearchInvocation(commandText) {
  const invocation = typeof commandText === 'string' && search.exec(commandText.trim());
  if (!invocation) return;
  const [, , command, flags, expression, , filter] = invocation;
  if ((command === 'rg' && flags === '-rn') || expression[1] === '-' || filter?.[1] === '-') return;
  return invocation;
}

export const localSearchTarget = command => localSearchInvocation(command)?.[5];

export function localRetrieval(name, args, result, workingDirectory) {
  if (!args || result.isError) return;
  const value = result.value;
  if (name === 'read' && typeof value?.path === 'string' && Array.isArray(value.lines)) {
    const range = [name, value.path, args.offset ?? null, args.limit ?? null];
    return record(range, null, value, value.lines.length === 0);
  }
  if (name === 'grep' || name === 'glob') {
    const entries = name === 'grep' ? value?.matches : value?.paths;
    if (!workingDirectory || !Array.isArray(entries)) return;
    const scope = [name, workingDirectory, args.path ?? null, args.include ?? null];
    return record(scope, args.pattern, entries, entries.length === 0);
  }
  if (name !== 'bash' || typeof args.command !== 'string' || value?.kind !== 'foreground' || !value.cwd
      || value.timedOut || value.aborted || value.stopped || value.signal || value.sandbox?.denied
      || value.stdout?.truncated !== false || value.stderr?.truncated !== false || value.stderr.text !== ''
      || ![0, 1].includes(value.exitCode) || typeof value.stdout?.text !== 'string') return;
  const invocation = localSearchInvocation(args.command);
  if (!invocation) return;
  const [, cd, command, flags, expression, target, filter, limit] = invocation;
  const scope = [name, value.cwd, cd, command, flags, target, limit];
  return record(scope, [expression, filter], value.stdout.text, value.stdout.text === '');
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
  previousLocal;

  remember(key, entry) {
    this.recent.delete(key);
    this.recent.set(key, entry);
    if (this.recent.size > RECENT_RESULTS) this.recent.delete(this.recent.keys().next().value);
  }

  observeLocal(current) {
    const previous = this.previousLocal;
    this.previousLocal = current;
    if (!current) return;
    this.previousFailed = false;
    const prior = this.recent.get(current.key);
    this.remember(current.key, current);
    if (current.empty && prior?.empty) return 'The same local retrieval again returned no evidence.';
    if (current.empty && previous?.empty && current.scope === previous.scope)
      return 'Two local retrievals in this same scope returned no evidence.';
    if (!current.empty && prior?.evidence === current.evidence)
      return 'This local retrieval returned the same evidence as before.';
  }

  observe(key, result) {
    const prior = this.recent.get(key);
    const failed = retrievalFailed(result);
    const sources = failed ? undefined : searchSourceSet(result);
    const sourcesRepeated = sources && [...this.recent.values()].some(entry => entry.sources === sources);
    const previousFailed = this.previousFailed;
    this.previousFailed = failed;
    this.remember(key, {failed, sources});

    if (failed && prior?.failed) return 'This same retrieval failed again.';
    if (failed && previousFailed) return 'The last two retrievals failed or yielded empty results.';
    if (sourcesRepeated) return 'A recent search returned the same set of source URLs.';
    if (!failed && prior && !prior.failed) return 'This retrieval already ran successfully earlier in the turn.';
  }
}

export const researchFeedback = observation => '\n\n[Qode research feedback] ' + observation
  + ' If a requested fact is still unresolved, choose a source or method that could resolve it. Otherwise answer with the evidence already available and identify any remaining uncertainty.';
