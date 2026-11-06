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

export class RetrievalBudget {
  count = 0;
  failures = 0;
  repeats = new Map();
  reason = '';
  begin(key) {
    if (this.reason) return this.reason;
    const repeated = (this.repeats.get(key) || 0) + 1;
    if (repeated > 2) this.reason = 'The same retrieval was requested three times.';
    else if (this.count >= 12) this.reason = 'This turn reached its limit of 12 retrieval attempts.';
    if (!this.reason) { this.count++; this.repeats.set(key, repeated); }
    return this.reason;
  }
  settle(result) {
    this.failures = retrievalFailed(result) ? this.failures + 1 : 0;
    if (this.failures >= 3) this.reason = 'Three consecutive retrievals failed or returned no usable data.';
  }
}

export const stopped = reason => 'QODE_RETRIEVAL_STOP: ' + reason
  + ' The task stopped to prevent a retrieval loop. Send a follow-up with a source or a narrower request to continue. Saved conversation and completed results are retained.';
