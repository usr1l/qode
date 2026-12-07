const MAX_QUESTION = 6000;
const MAX_FACETS = 20;
const MAX_PASSAGES = 16;
const MAX_EXCERPT = 640;
const MAX_DOCUMENT = 100000;
const SOURCE_LABEL = /\b(?:source(?: URL)?\s*:?\s*(https?:\/\/[^\s<>]+)|(?:source|document(?: title)?|excerpt|passage|evidence):\s*([^\r\n]{0,200}))\s*$/i;
const ORIGINAL_HEADER = /^(?:([\p{L}\p{N}][^<>\r\n]{0,190}?)\.[ \t]+)?Original URL[ \t]*:?[ \t]+(\S+)[ \t]*$/iu;
const SYNTHESIS = /\b(?:comparison|synthesi[sz]\w*|compile|consolidate|final report|combined report|compare|summari[sz]\w*)\b/i;
const SOURCE_NOUN = '(?:evidence|sources?|passages?|documents?|reports?|papers?|publications?|filings?|releases?|bulletins?|advisories)';
const PRIOR = '(?:earlier|previous|prior|above|collected|provided|supplied|gathered)';
const SHARED = new RegExp('\\b(?:in this (?:session|chat|conversation|thread)|'
  + PRIOR + '\\b.{0,40}\\b' + SOURCE_NOUN + '|' + SOURCE_NOUN + '\\b.{0,40}\\b' + PRIOR + ')\\b', 'is');
const STOP = new Set('a an and are as at be by can cite compare document evidence for from how i in is it my of on or our report session source that the their this to use was were what when where which with write you your'.split(' '));
const UNIT = /\b(?:s|ft|km|m|mm|kg|lb|mi|mph|gmt|utc)\b/;
const MONTH = 'Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|Jun(?:e)?|Jul(?:y)?|Aug(?:ust)?|Sep(?:t(?:ember)?)?|Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?';
const CALENDAR_DAY = new RegExp(`\\b(?:\\d{4}-\\d{1,2}-\\d{1,2}|\\d{1,2}[/.]\\d{1,2}[/.]\\d{2,4}|(?:${MONTH})\\.?[ \\t]+\\d{1,2}(?:st|nd|rd|th)?|\\d{1,2}(?:st|nd|rd|th)?[ \\t]+(?:${MONTH})\\.?)\\b`, 'i');
const YEAR = /\b(?:1\d{3}|20\d{2}|21\d{2})\b/;
const DURATION = /\b\d[\d,.]*\s*(?:ms|s|sec(?:ond)?s?|mins?|minutes?|hours?|hrs?|days?|weeks?|months?|years?)\b/i;
const CLOCK_TIME = /\b\d{1,4}:\d\d(?::\d\d(?:\.\d+)?)?\b|\b\d{1,2}\s*[ap]\.m\./i;
const MARKUP = /<\/?[a-z][^<>]*>|<!--|&(?:nbsp|lt|gt);/i;
const NAVIGATION = /^\s*(?:#{1,6}\s|\[[^\]]+\]|skip (?:to|navigation)|site navigation|table of contents|breadcrumb|search (?:this|the) (?:site|website)|(?:previous|next) page)\b/i;
const segmenter = new Intl.Segmenter('en', {granularity: 'sentence'});
const EQUIVALENT_TERMS = new Map(Object.entries({
  feet: 'ft', foot: 'ft', seconds: 's', second: 's', sec: 's', kilometers: 'km', kilometer: 'km',
  lost: 'loss', outage: 'loss', farthest: 'maximum', furthest: 'maximum', greatest: 'maximum',
  offset: 'distance', radius: 'distance', away: 'distance',
}));

const words = text => text.toLowerCase().replace(/(?<=\p{L})(?=\d)|(?<=\d)(?=\p{L})/gu, ' ')
  .match(/[\p{L}\p{N}]+/gu) ?? [];
const stem = word => EQUIVALENT_TERMS.get(word)
  ?? (word.length >= 5 ? word.replace(/(?:ing|ed|es|s)$/, '').replace(/(.)\1$/, '$1') : word);
const terms = text => [...new Set(words(text).filter(word => !STOP.has(word)).map(stem))];

function hasAnotherSource(text) {
  const lines = text.split(/\r?\n/);
  return lines.some((line, index) => {
    if (/^\s*>/.test(line)) return false;
    const match = SOURCE_LABEL.exec(line);
    if (!match) return false;
    if (match[1] || /^https?:\/\//i.test(match[2]?.trim() ?? '')) return true;
    // A bare document heading needs its own detached body. A source label
    // embedded in a sentence or blockquote does not declare another document.
    return !lines[index + 1]?.trim() && lines.slice(index + 2).some(part => part.trim())
      && !/[.!?][ \t]/.test(line.slice(0, match.index));
  });
}

export function nativeSuppliedSources(event) {
  if (event?.type !== 'user/message' || event.surfaceOp !== 'append' || event.data.source?.kind !== 'user') return [];
  const {content} = event.data;
  if (!content?.length || content.some(block => block.type !== 'text' || typeof block.text !== 'string')) return [];
  if (content.reduce((length, block) => length + block.text.length + 1, 0) > MAX_DOCUMENT) return [];
  const document = splitSuppliedDocument(content.map(block => block.text).join('\n'));
  return document?.sources ?? (document?.source ? [document.source] : []);
}

export function nativeSuppliedEvidence(event) {
  const sources = nativeSuppliedSources(event);
  return sources.length === 1 ? sources[0] : undefined;
}

// Each original needs its own standalone header and body. Source labels inside
// quoted or fenced material cannot establish boundaries between originals.
export function splitSuppliedDocument(text) {
  if (!/original url/i.test(text.slice(0, 3000))) return splitSingleDocument(text);
  const headers = [];
  let fence;
  let start = 0;
  let previousBlank = true;
  let request;
  // Keep original offsets so quotations preserve the submitted line endings.
  for (const line of text.slice(0, MAX_DOCUMENT + 1).split('\n')) {
    const value = line.trimEnd();
    const delimiter = /^ {0,3}(`{3,}|~{3,})(.*)$/.exec(value);
    if (delimiter) {
      if (!fence) fence = delimiter[1];
      else if (delimiter[1].startsWith(fence) && !delimiter[2].trim()) fence = undefined;
    }
    const header = !fence && ORIGINAL_HEADER.exec(value);
    if (header) {
      if (request === undefined) {
        if (start > 3000) break;
        request = text.slice(0, start).trim();
        const earlier = splitSingleDocument(request);
        if (earlier) return {request: earlier.request};
      }
      if (!previousBlank || text.length > MAX_DOCUMENT) return {request};
      const title = header[1] ? header[1] + '. ' : '';
      headers.push({start, header: title + 'Source URL ' + header[2], bodyStart: start + value.length});
    }
    previousBlank = !value;
    start += line.length + 1;
  }
  if (!headers.length) return splitSingleDocument(text);
  const sources = headers.map(({header, bodyStart}, i) =>
    splitSingleDocument(header + text.slice(bodyStart, headers[i + 1]?.start))?.source);
  if (sources.some(source => !source?.url) || new Set(sources.map(source => source.url)).size !== sources.length)
    return {request};
  return sources.length === 1 ? {request, source: sources[0]} : {request, sources};
}

// Only the text outside a declared source can describe the user's task.
function splitSingleDocument(text) {
  let offset = 0;
  for (const line of text.slice(0, 3001).split('\n', 25)) {
    const lineStart = offset;
    offset += line.length + 1;
    if (offset > 3000) break;
    const match = SOURCE_LABEL.exec(line);
    if (!match) continue;
    const preamble = text.slice(0, lineStart).trim();
    const directions = {request: preamble};
    if (text.length > MAX_DOCUMENT) return directions;
    const declared = match[1] ?? match[2]?.trim();
    let url;
    if (/^https?:\/\//i.test(declared ?? '')) {
      if (declared.length > 400) return directions;
      try {
        const parsed = new URL(declared);
        if (parsed.username || parsed.password) return directions;
        url = declared;
      } catch { return directions; }
    }
    // Only quote the separated source body. The prose introducing it is
    // user direction, even if it contains topic keywords and numbers.
    const rest = text.slice(offset);
    const title = line.slice(0, match.index).trim().replace(/[,;:]+$/, '');
    if (hasAnotherSource(title) || hasAnotherSource(rest)) {
      // A plain list of URLs belongs to the request. A second document body has
      // ambiguous provenance, so only the directions before the header qualify.
      const labels = text.slice(lineStart).trim().split(/\r?\n/).filter(part => part.trim());
      if (labels.every(part => /^\s*source(?: URL)?\s*:?\s*https?:\/\/[^\s<>]+\s*$/i.test(part))) return {request: text};
      return directions;
    }
    const separation = /\r?\n[ \t]*\r?\n|^[ \t]*\r?\n/.exec(rest.slice(0, 800));
    if (!separation) return directions;
    const body = rest.slice(separation.index + separation[0].length).trim();
    if (body.length < 120) return directions;
    const request = [preamble, rest.slice(0, separation.index).trim()].filter(Boolean).join('\n\n');
    return {request, source: {url, label: (title || (url ? undefined : declared)
      || 'Supplied document')?.slice(0, 200), pieces: [body]}};
  }
}

function structuredFacets(text) {
  const first = text.indexOf('{');
  const last = text.lastIndexOf('}');
  if (first < 0 || last <= first) return [];
  let shape;
  try { shape = JSON.parse(text.slice(first, last + 1)); } catch { return []; }
  if (!shape || typeof shape !== 'object' || Array.isArray(shape)) return [];
  const result = [];
  for (const [entity, fields] of Object.entries(shape)) {
    if (!fields || typeof fields !== 'object' || Array.isArray(fields) || entity.length > 80) continue;
    for (const [field, value] of Object.entries(fields)) {
      if (result.length >= MAX_FACETS) return result;
      if (value !== null || !/^[\p{L}\p{N}_ -]{3,100}$/u.test(field)
          || /^(?:source|citation|url|reference)s?$/i.test(field)) continue;
      result.push({question: field.replaceAll('_', ' '), entity, context: text.slice(0, first).slice(0, 800)});
    }
  }
  return result;
}

export function isSynthesisOfEarlierSources(text) {
  return Boolean(text) && text.length <= MAX_QUESTION && SYNTHESIS.test(text) && SHARED.test(text);
}

export function synthesisQuestions(messages) {
  const input = messages.findLast(message => message.source.kind === 'user');
  if (!input?.content.every(block => block.type === 'text')) return [];
  const text = input.content.map(block => block.text).join('\n');
  if (!isSynthesisOfEarlierSources(text)) return [];
  return questionsForRequest(text);
}

export function questionsForRequest(text) {
  if (typeof text !== 'string' || !text.trim() || text.length > MAX_QUESTION) return [];
  const fields = structuredFacets(text);
  if (fields.length) return fields;
  const prose = text.replace(/https?:\/\/[^\s<>]+/gi, '').trim();
  const lines = prose.split(/\r?\n/).map(line => line.trim()).filter(line => terms(line).length >= 2);
  const urls = new Map();
  for (const match of text.matchAll(/^([^\r\n]{0,90}?)\s*(https?:\/\/[^\s<>]+)\s*$/gim)) {
    const url = comparableUrl(match[2]);
    if (url && !urls.has(url)) urls.set(url, match[1].trim());
    if (urls.size >= MAX_FACETS) break;
  }
  if (urls.size >= 3 && lines.length) {
    return [...urls].map(([url, label]) => ({url, question: [label, lines[0].slice(0, 500)].filter(Boolean).join(' ')}));
  }
  const listed = [...text.matchAll(/^\s*(?:[-*]|\d+[.)]|(?:[a-z]\w*[_-][\w-]+|[a-z]+\d+)[.)])\s+(.{8,260})$/gim)].map(match => match[1]);
  if (listed.length) return listed.slice(0, MAX_FACETS);
  return lines.slice(0, 4).map(line => line.slice(0, 520));
}

function comparableUrl(value) {
  if (typeof value !== 'string' || value.length > 2048) return;
  try {
    const url = new URL(value);
    if (!['http:', 'https:'].includes(url.protocol) || url.username || url.password) return;
    url.hash = '';
    return url.href;
  } catch { /* Invalid source-list entries have no scoped facet. */ }
}

function facetTerms(entry) {
  const question = typeof entry === 'string' ? entry : entry?.question;
  if (typeof question !== 'string' || !question.trim() || question.length > 600) return;
  const entity = typeof entry === 'object' && typeof entry.entity === 'string' ? terms(entry.entity) : [];
  const field = terms(question).filter(term => term.length > 1 || UNIT.test(term)).slice(0, 20);
  if (!field.length) return;
  const context = typeof entry === 'object' && typeof entry.context === 'string' ? terms(entry.context) : [];
  const temporal = /\bdates?\b|YYYY-MM-DD/i.test(question) ? 'date'
    : /\byears?\b/i.test(question) ? 'year' : /\b(?:time|times|timestamp|elapsed)\b/i.test(question) ? 'time' : undefined;
  return {field, entity, context, url: comparableUrl(entry?.url), temporal, elapsed: /\belapsed\b/i.test(question),
    landed: /^landed$/i.test(question.trim())};
}

function temporalValue(excerpt, temporal) {
  if (temporal === 'date') return CALENDAR_DAY.test(excerpt) ? YEAR.test(excerpt) ? 2 : 1 : 0;
  if (temporal === 'year') return YEAR.test(excerpt) ? 1 : 0;
  if (temporal === 'time') return CLOCK_TIME.test(excerpt) || DURATION.test(excerpt) ? 1 : 0;
  return 0;
}

function proseSpans(line) {
  if (!MARKUP.test(line)) return [line];
  // Some earlier providers kept raw HTML in their text previews. Recover
  // contiguous text inside prose elements without quoting tags or navigation.
  const body = line.replace(/<(head|nav|header|footer|script|style)\b[^>]*>.*?<\/\1>/gi, '<ignored/>');
  return [...body.matchAll(/<(p|li|dt|dd|td)\b[^>]*>(.*?)<\/\1>/gi)]
    .flatMap(match => match[2].split(/<[^>]+>/).filter(span => !MARKUP.test(span)));
}

function scoreExcerpt(excerpt, excerptTerms, facet, identity) {
  const {field, entity, elapsed, landed, context} = facet;
  const includes = term => excerptTerms.has(term);
  if (entity.length && !entity.every(term => identity.has(term)
      || (!/^\d+$/.test(term) && includes(term)))) return 0;
  const numberedSource = field.findIndex(term => /^\d+$/.test(term));
  if (!entity.length && numberedSource > 0 && identity.has(field[numberedSource - 1])
      && [...identity].some(term => /^\d+$/.test(term))
      && !identity.has(field[numberedSource]) && !includes(field[numberedSource])) return 0;
  const matches = field.filter(term => includes(term));
  if (field.includes('distance') && !includes('distance')
      && /\b\d[\d,.]*\s+(?:feet|meters?|miles?|kilometers?|ft|km)\s+from\b/i.test(excerpt)) matches.push('distance');
  const clock = elapsed && /\b\d{1,4}:\d\d:\d\d(?:\.\d+)?\b/.test(excerpt);
  const noLanding = landed && /\b(?:landing (?:was )?(?:aborted|cancelled)|aborted during.{0,30}flight|did not land)\b/i.test(excerpt);
  const weight = term => UNIT.test(term) ? 0.35 : 1;
  if (!matches.some(term => /\p{L}/u.test(term) && !UNIT.test(term)) && !noLanding) return 0;
  if (!entity.length && matches.length < Math.min(field.length, 2)) return 0;
  if (elapsed && !clock) return 0;
  const timing = temporalValue(excerpt, facet.temporal);
  if (facet.temporal && !timing) return 0;
  const relevance = matches.reduce((sum, term) => sum + weight(term), 0)
    + Number(clock && !includes('elaps'));
  const direct = /\b(?:landed|touched down|landing occurred|touchdown was)\b/i.test(excerpt);
  const unit = field.some(term => UNIT.test(term) && includes(term)) && /\d[\d,.]*\s*[\p{L}]/u.test(excerpt);
  const termContext = context.filter(term => includes(term)).length;
  const uncertainty = /\b(?:reported seeing|was designed to|was planned to|could travel)\b/i.test(excerpt);
  return relevance / field.reduce((sum, term) => sum + weight(term), 0)
    + timing * 0.18 + (noLanding ? 1.2 : 0) + (direct ? 0.18 : 0) + (unit ? 0.12 : 0)
    + Math.min(termContext, 4) * 0.035 - (uncertainty ? 0.14 : 0);
}

export function rankResearchPassages(sources, questions, signal) {
  const facets = questions.slice(0, MAX_FACETS).map(facetTerms).filter(Boolean);
  const best = new Array(facets.length);
  for (const source of sources) {
    signal?.throwIfAborted();
    const identity = new Set(terms([source.url, source.label].filter(Boolean).join(' ')));
    const urls = [comparableUrl(source.url), comparableUrl(source.requestedUrl)];
    const scoped = facets.map(facet => !facet.url || urls.includes(facet.url));
    if (!scoped.some(Boolean)) continue;
    const scan = (piece, excerptFormat) => {
      for (const line of piece.split('\n')) {
        signal?.throwIfAborted();
        if (line.length < 30 || line.length > 8000 || /^\s*\[/.test(line) || NAVIGATION.test(line)) continue;
        for (const span of proseSpans(line)) {
          let previous;
          for (const {segment} of segmenter.segment(span)) {
            const preceding = previous;
            previous = segment;
            const excerpt = segment.trim();
            if (excerpt.length < 30 || excerpt.length > MAX_EXCERPT) continue;
            const excerptTerms = new Set(terms(excerpt));
            facets.forEach((facet, index) => {
              if (!scoped[index]) return;
              const score = scoreExcerpt(excerpt, excerptTerms, facet, identity);
              if (score <= (best[index]?.score ?? 0)) return;
              const contextual = preceding && /^(?:it|this|its|these|they)\b/i.test(excerpt)
                && preceding.length + segment.length <= MAX_EXCERPT ? (preceding + segment).trim() : excerpt;
              best[index] = {score, passage: {...source.origin, excerpt: contextual,
                ...(excerptFormat ? {excerptFormat} : {})}};
            });
          }
        }
      }
    };
    source.pieces.forEach(piece => scan(piece));
    source.focused?.forEach(piece => scan(piece, 'normalized-page-excerpt'));
  }
  const seen = new Set();
  return best.flatMap(match => {
    const {passage} = match;
    const key = JSON.stringify([passage.url ?? passage.label, passage.excerpt]);
    if (seen.has(key)) return [];
    seen.add(key);
    return [passage];
  }).slice(0, MAX_PASSAGES);
}
