// Summarize observed actions without exposing tool output or private reasoning.
import {localSearchTarget} from '../retrieval-policy/policy.mjs';

export function activityText(value, limit = 160) {
  return typeof value === 'string'
    ? value.replace(/[\x00-\x1f\x7f-\x9f\u202a-\u202e\u2066-\u2069]/g, ' ').trim().slice(0, limit)
    : '';
}

function toolArguments(input) {
  if (typeof input !== 'string' || input.length > 8192) return {};
  try {
    const value = JSON.parse(input);
    return value && typeof value === 'object' && !Array.isArray(value) ? value : {};
  } catch {
    return {};
  }
}

function sourceURL(value) {
  if (typeof value !== 'string') return '';
  try {
    const url = new URL(value);
    return ['http:', 'https:'].includes(url.protocol) ? activityText(url.hostname + url.pathname, 130) : '';
  } catch {
    return '';
  }
}

export function researchAction(name, rawArguments) {
  const args = toolArguments(rawArguments);
  if (name === 'web_search' || (name === 'browser' && args.action === 'search')) {
    const query = activityText(Array.isArray(args.queries) ? args.queries[0] : args.query, 130);
    return {route: 'web', text: query ? 'Searching for ' + query : 'Searching the web'};
  }
  if (name === 'web_fetch' || (name === 'browser' && args.action === 'open')) {
    const source = sourceURL(args.url);
    return {route: 'web', text: source ? 'Opening ' + source : 'Opening a web source'};
  }
  if (name === 'read') {
    const path = activityText(args.path ?? args.file_path, 135);
    return {route: 'local', text: path ? 'Reading ' + path : 'Reading a local file'};
  }
  if (name === 'grep' || name === 'glob') {
    const path = activityText(args.path, 126);
    return {route: 'local', text: path ? 'Searching files in ' + path : 'Searching local files'};
  }
  if (name === 'bash') {
    const path = activityText(localSearchTarget(args.command), 135);
    if (path) return {route: 'local', text: 'Searching ' + path};
  }
  return null;
}

const MAX_CHECKPOINTS = 16;

export class ResearchActivity {
  action = '';
  checkpoints = [];
  route = '';
  nextId = 1;
  evidencePending = false;

  checkpoint(kind, text) {
    const value = activityText(text, 240);
    const last = this.checkpoints.at(-1);
    if (!value || (last?.kind === kind && last.text === value)) return;
    this.checkpoints.push({id: this.nextId++, kind, text: value});
    if (this.checkpoints.length > MAX_CHECKPOINTS) this.checkpoints.shift();
  }

  start(action, concurrent) {
    this.action = action?.text ?? '';
    if (!action || concurrent) return;
    if (this.route && this.route !== action.route) {
      this.checkpoint('approach', action.route === 'local' ? 'Switched to local files.' : 'Switched to web sources.');
      this.evidencePending = true;
    }
    this.route = action.route;
  }

  sourceOpened(action) {
    if (this.evidencePending && action?.text.match(/^(?:Opening|Reading) /)) {
      this.checkpoint('evidence', action.text.replace(/^Opening /, 'Opened ').replace(/^Reading /, 'Read ') + '.');
      this.evidencePending = false;
    }
  }

  repeated(observation) {
    this.checkpoint('repeated', observation);
    this.evidencePending = true;
  }

  compacted(event) {
    if (event.phase === 'cancelled') this.checkpoint('compaction', 'Context compaction was interrupted.');
    else if (event.phase === 'failed') this.checkpoint('compaction', 'Context compaction failed.');
    else if (event.phase === 'completed' && event.durable_progress === true) {
      const {before_tokens: before, after_tokens: after} = event;
      const counts = Number.isSafeInteger(before) && before >= 0 && Number.isSafeInteger(after) && after >= 0;
      const detail = counts ? ' from ' + before.toLocaleString('en-US') + ' to ' + after.toLocaleString('en-US') + ' estimated tokens' : '';
      this.checkpoint('compaction', 'Compacted context' + detail + '.');
    }
  }
}
