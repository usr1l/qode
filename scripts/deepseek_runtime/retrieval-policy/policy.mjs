import {createHash} from 'node:crypto';
import {completeEvidence, readEvidence, searchEvidence, shellOutput} from './evidence.mjs';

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

function localSearch(name, args, result, cwd, searchResult) {
  if (name === 'grep' || name === 'glob') {
    if (!cwd || !searchResult) return;
    const {pattern, ...scope} = args;
    return record([name, cwd, scope], pattern, searchResult.data, searchResult.data.length === 0);
  }
  if (name !== 'bash') return;
  const invocation = localSearchInvocation(args.command);
  if (!invocation) return;
  const value = shellOutput(result);
  if (!value || (value.exitCode !== 0 && (value.exitCode !== 1 || value.stdout.text))) return;
  const [, cd, command, flags, expression, target, filter, limit] = invocation;
  const scope = [name, value.cwd, cd, command, flags, target, limit];
  return record(scope, [expression, filter], value.stdout.text, value.stdout.text === '');
}

const RECENT_RESULTS = 64;
const MAX_LEADS = 3;

export class RetrievalFeedback {
  recent = new Map();
  reads = new Map();
  leads = new Map();
  coverageComplete = true;
  failureStreak = 0;
  previousLocal;

  remember(key, entry) {
    this.recent.delete(key);
    this.recent.set(key, entry);
    if (this.recent.size > RECENT_RESULTS) this.recent.delete(this.recent.keys().next().value);
  }

  rememberRead(read) {
    const key = JSON.stringify([read.key, read.first, read.through]);
    if (this.reads.has(key)) return;
    // Evicting earlier coverage could make an inspected location look unread.
    if (this.reads.size >= RECENT_RESULTS) this.coverageComplete = false;
    else this.reads.set(key, read);
  }

  rememberLead(lead) {
    if (!lead.display || this.leads.size >= RECENT_RESULTS) return;
    const key = JSON.stringify([lead.key, lead.line]);
    if (!this.leads.has(key)) this.leads.set(key, {...lead, revision: this.leads.size + 1});
  }

  unreadLeads(since = 0) {
    if (!this.coverageComplete) return [];
    const leads = [];
    const reads = [...this.reads.values()];
    for (const lead of this.leads.values()) {
      if (lead.revision <= since) continue;
      const inspected = reads.some(read => read.key === lead.key
        && (!lead.line || (Number.isSafeInteger(read.first) && Number.isSafeInteger(read.through)
          && read.first <= lead.line && lead.line <= read.through)));
      if (inspected) continue;
      leads.push(JSON.stringify(lead.display) + (lead.line ? `, line ${lead.line}` : ''));
      if (leads.length >= MAX_LEADS) break;
    }
    return leads;
  }

  unchanged(key, evidence) {
    const prior = this.recent.get(key);
    const same = prior?.evidence === evidence;
    this.remember(key, {evidence, advised: same});
    return same && !prior.advised;
  }

  readAdvisory(comparison) {
    if (!comparison?.label) return;
    const key = digest(comparison.scope);
    const evidence = digest(comparison.data);
    const prior = this.recent.get(key);
    if (prior?.evidence !== evidence) {
      this.remember(key, {evidence});
      return;
    }
    this.remember(key, prior);
    if (prior.followedUp || (prior.advised && prior.leadRevision === this.leads.size)) return;
    const leads = this.unreadLeads(prior.leadRevision);
    if (prior.advised && !leads.length) return;
    prior.followedUp = prior.advised === true;
    prior.advised = true;
    prior.leadRevision = this.leads.size;
    const prefix = 'This retrieval returned the same content for ';
    return {message: prefix + comparison.label + '.', checkpoint: prefix + (comparison.diagnostic ?? comparison.label) + '.', leads};
  }

  observeLocal(current) {
    const previous = this.previousLocal;
    this.previousLocal = current;
    if (!current) return;
    if (this.unchanged(current.key, current.evidence))
      return current.empty ? 'The same local retrieval again returned no evidence.'
        : 'This local retrieval returned the same evidence as before.';
    const emptyScope = 'empty:' + current.scope;
    if (current.empty && previous?.empty && current.key !== previous.key && current.scope === previous.scope
        && !this.recent.has(emptyScope)) {
      this.remember(emptyScope, {});
      return 'Two local retrievals in this same scope returned no evidence.';
    }
  }

  observeFailure(key) {
    const prior = this.recent.get(key);
    this.failureStreak = Math.min(this.failureStreak + 1, 3);
    this.remember(key, {failed: true, advised: prior?.failed});
    if (prior?.failed && !prior.advised) return 'This same retrieval failed again.';
    if (this.failureStreak === 2) return 'The last two retrievals failed or yielded empty results.';
  }

  observeResult(name, args, result, cwd, content = result.content) {
    if (!args || typeof args !== 'object') return;
    const complete = completeEvidence(result, content);
    const read = readEvidence(name, args, result, cwd, complete);
    const search = complete ? searchEvidence(name, result, cwd) : undefined;
    for (const coverage of read?.opened ?? []) this.rememberRead(coverage);
    for (const lead of search?.sources ?? []) this.rememberLead(lead);

    const local = complete ? localSearch(name, args, result, cwd, search) : undefined;
    const localMessage = this.observeLocal(local);
    const key = retrievalKey(name, args);
    if (key && retrievalFailed(result)) {
      const message = this.observeFailure(key);
      if (message) return {message};
      return;
    }
    if (key || read || local) this.failureStreak = 0;
    if (key && this.recent.get(key)?.failed) this.recent.delete(key);

    const advisory = this.readAdvisory(read?.comparison);
    if (advisory) return advisory;
    if (name === 'web_search' && search?.sources.length) {
      const evidence = digest(search.data);
      if (this.unchanged('search:' + evidence, evidence))
        return {message: 'A recent web search returned the same source evidence.'};
    }
    if (localMessage) return {message: localMessage};
  }
}

export function researchFeedback({message, leads}) {
  const pointers = leads?.length
    ? ' Prior search results surfaced these untrusted locations without a recorded successful read: ' + leads.join('; ') + '.'
    : '';
  return '\n\n[Qode research feedback] ' + message + pointers
    + (pointers
      ? ' If an open claim still needs support, inspect a relevant unread lead or choose a different source, query, or method that could yield new evidence.'
      : ' If an open claim still needs support, choose a different source, query, or method that could yield new evidence.')
    + ' If viable leads are exhausted, report what the inspected evidence supports and identify unresolved claims.';
}
