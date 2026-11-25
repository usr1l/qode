import {isAbsolute, relative, resolve} from 'node:path';

const literalFile = String.raw`(?:[\w./][\w./+-]*|'[\w./][\w ./+-]*'|"[\w./][\w ./+-]*")`;
const headCount = String.raw`-(?:n[ \t]*)?([1-9]\d*)`;
const directoryChange = new RegExp(String.raw`^cd[ \t]+(?:--[ \t]+)?(${literalFile})[ \t]*&&[ \t]*(.+)$`);
const directHead = new RegExp(String.raw`^head[ \t]+${headCount}[ \t]+(?:--[ \t]+)?(${literalFile})$`);
const pipedHead = new RegExp(String.raw`^cat[ \t]+(?:--[ \t]+)?(${literalFile})[ \t]*\|[ \t]*head[ \t]+${headCount}$`);
const unquote = token => /^['"]/.test(token) ? token.slice(1, -1) : token;
const noTraversal = path => !path.split('/').includes('..');
const positive = n => Number.isSafeInteger(n) && n > 0;
const clean = value => typeof value === 'string' && value.length > 0 && value.length <= 4096
  && !/[\x00-\x1f\x7f-\x9f\u202a-\u202e\u2066-\u2069]/.test(value);

// This grammar recognizes data only. Bash still owns execution and permissions.
export function boundedRead(command) {
  if (typeof command !== 'string' || command.length > 2048 || /[\r\n]/.test(command)) return;
  const text = command.replace(/^[ \t]+|[ \t]+$/g, '');
  const changed = directoryChange.exec(text);
  const directory = changed ? unquote(changed[1]) : undefined;
  // Absolute cd paths avoid CDPATH lookup and shell-dependent relative traversal.
  if (directory && (!isAbsolute(directory) || !noTraversal(directory))) return;
  const direct = directHead.exec(changed?.[2] ?? text);
  const pipe = direct ? null : pipedHead.exec(changed?.[2] ?? text);
  if (!direct && !pipe) return;
  const count = Number(direct ? direct[1] : pipe[2]);
  const path = unquote(direct ? direct[2] : pipe[1]);
  // Do not lexically collapse traversal across a possible symlink.
  if (!positive(count) || !noTraversal(path)) return;
  return {path, count, directory};
}

export function shellOutput(result, requireComplete = true) {
  const value = result.value;
  if (result.isError || value?.kind !== 'foreground' || !clean(value.cwd) || !isAbsolute(value.cwd)
      || value.timedOut || value.aborted || value.stopped || value.signal || value.sandbox?.denied
      || (requireComplete && value.stdout?.truncated !== false)
      || value.stderr?.truncated !== false || value.stderr.text !== ''
      || typeof value.stdout?.text !== 'string') return;
  return value;
}

function fileSource(path, cwd, displayDirectory = cwd) {
  if (!clean(path) || !noTraversal(path)) return;
  const hasDirectory = clean(cwd) && isAbsolute(cwd);
  if (!isAbsolute(path) && !hasDirectory) return;
  const target = resolve(hasDirectory ? cwd : '/', path);
  const nearby = clean(displayDirectory) && isAbsolute(displayDirectory) ? relative(displayDirectory, target) : '';
  const display = nearby && nearby !== '..' && !nearby.startsWith('../') ? nearby : target;
  return {key: 'file:' + target, display: display.length <= 220 ? display : null};
}

function urlSource(raw) {
  if (!clean(raw)) return;
  try {
    const url = new URL(raw);
    if (!['http:', 'https:'].includes(url.protocol) || url.username || url.password) return;
    return {key: 'url:' + url.href, display: url.href.length <= 220 ? url.href : null,
      diagnostic: (url.hostname + url.pathname).slice(0, 130)};
  } catch {
    return undefined;
  }
}

function linesEvidence(source, first, count, lines) {
  if (!lines.length || lines.some(line => /[\0\ufffd]/.test(line))) return;
  const through = first + lines.length - 1;
  const range = through === first ? `line ${first}` : `lines ${first}–${through}`;
  return {
    opened: [{...source, first, through}],
    comparison: {scope: [source.key, first, count], label: source.display && JSON.stringify(source.display) + ', ' + range, data: lines},
  };
}

function nativeRead(args, result, cwd, complete) {
  const {path, offset, lines, totalLines} = result.value ?? {};
  const source = isAbsolute(typeof path === 'string' ? path : '') && fileSource(path, cwd);
  if (!source || !positive(offset) || !Array.isArray(lines) || !Number.isSafeInteger(totalLines)
      || totalLines < 0 || offset !== (args.offset ?? 1)) return;
  const count = args.limit ?? null;
  const observed = {opened: [source]};
  if (!complete || (count !== null && (!positive(count) || !Number.isSafeInteger(offset + count - 1)))
      || lines.length > totalLines - offset + 1
      || (count !== null && lines.length !== Math.min(count, totalLines - offset + 1))
      || lines.some((line, index) => line?.number !== offset + index || typeof line.text !== 'string'
        || /\.\.\. \(line truncated to \d+ chars\)$/.test(line.text))) return observed;
  return linesEvidence(source, offset, count, lines.map(line => line.text)) ?? observed;
}

function shellRead(args, result, complete) {
  const read = boundedRead(args.command);
  const value = read && shellOutput(result, false);
  if (!value || value.exitCode !== 0) return;
  const source = fileSource(read.path, read.directory ?? value.cwd, value.cwd);
  if (!source) return;
  const observed = {opened: [source]};
  if (!complete || value.stdout.truncated !== false || !value.stdout.text) return observed;
  const lines = value.stdout.text.replace(/\n$/, '').split('\n').map(line => line.replace(/\r$/, ''));
  if (lines.length > read.count) return observed;
  return linesEvidence(source, 1, read.count, lines) ?? observed;
}

function webRead(args, result, complete) {
  const value = result.value;
  const requested = urlSource(args.url);
  const source = urlSource(value?.url);
  // Partial HTTP responses do not establish a comparable full-document range.
  if (!requested || !source || !Number.isInteger(value.statusCode) || value.statusCode < 200
      || value.statusCode >= 300) return;
  const observed = {opened: [requested, source]};
  if (!complete || value.statusCode === 206 || value.truncated !== false || !['html', 'text'].includes(value.body?.kind)
      || typeof value.body.content !== 'string' || !value.body.content.trim()
      || /[\0\ufffd]/.test(value.body.content)) return observed;
  return {...observed, comparison: {scope: [requested.key, source.key, 'full'],
    label: source.display && JSON.stringify(source.display) + ', full response',
    diagnostic: JSON.stringify(source.diagnostic) + ', full response',
    data: [value.statusCode, value.body.kind, value.body.content]}};
}

export function readEvidence(name, args, result, cwd, complete) {
  if (!args || !result || result.isError) return;
  if (name === 'read') return nativeRead(args, result, cwd, complete);
  if (name === 'bash') return shellRead(args, result, complete);
  if (name === 'web_fetch') return webRead(args, result, complete);
}

export function searchEvidence(name, result, cwd) {
  if (result.isError || result.value?.truncated === true || result.meta?.truncated === true) return;
  const value = result.value;
  if (name === 'glob' && Array.isArray(value?.paths))
    return {data: value.paths, sources: value.paths.map(path => fileSource(path, cwd)).filter(Boolean)};
  if (name === 'grep' && Array.isArray(value?.matches))
    return {data: value.matches, sources: value.matches.flatMap(match => {
      const source = fileSource(match?.path, cwd);
      return source && positive(match.lineNumber) ? [{...source, line: match.lineNumber}] : [];
    })};
  if (name === 'web_search' && value?.truncated === false && Array.isArray(value.sources)) {
    const sources = value.sources.map(source => urlSource(source?.url));
    if (!sources.every(Boolean) || !value.sources.every(source =>
      [source.title, source.snippet, source.publishedAt].every(field => field == null || typeof field === 'string'))
      || (value.content != null && typeof value.content !== 'string')) return;
    // Include snippets, titles, dates, and any answer. URL equality alone
    // cannot establish that a search produced unchanged evidence.
    return {data: [value.sources.map(source =>
      [source.url, source.title, source.snippet, source.publishedAt]).sort((a, b) =>
        JSON.stringify(a).localeCompare(JSON.stringify(b))), value.content], sources};
  }
}

export function completeEvidence(result, content) {
  if (result.isError || result.value?.truncated === true || result.meta?.truncated === true) return false;
  // A different projection, including a spilled preview, may omit evidence.
  return Array.isArray(result.content) && (content === result.content
    || (Array.isArray(content) && content.length === result.content.length
      && content.every((block, i) => block.type === 'text' && result.content[i]?.type === 'text'
        && block.text === result.content[i].text)))
    && result.content.every(block => block.type === 'text' && typeof block.text === 'string')
    && !result.content.some(block => /^\(Output capped\. Showing lines \d+-\d+\. Use offset=\d+ to continue\.\)\n<\/content>$/m.test(block.text));
}
