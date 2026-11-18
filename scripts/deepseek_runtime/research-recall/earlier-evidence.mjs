// Rank only preserved source passages. An excerpt is copied verbatim, with
// a source identity, across one sentence within a single retained span.
const MAX_QUESTION = 1800;
const MAX_QUERY_WORDS = 24;
const MAX_EXCERPT = 420;
const EARLIER = /\b(?:earlier|previous(?:ly)?|prior|above|already)\b/i;
const SOURCE = /\b(?:web|sources?|pages?|links?|articles?|reports?|sites?|references?|citations?)\b/i;
const REQUEST = /\b(?:use|reuse|cite|quote|refer to|revisit|look at|from)\b/i;
const SHARED = /\b(?:we|you)\s+(?:(?:already|previously)\s+)?(?:checked|consulted|opened|fetched|found|used|looked at|read|searched)\b|\b(?:this|our|the same)\s+(?:chat|conversation|thread)\b/i;
const STOP = new Set(('about already above across again and are at been before being by can check checked cite could did do does earlier fetch fetched for found from give had has have how in into is it its last link links look looked may me might much of on opened or our please prior previous previously read recall refer report reports reuse revisit same search searched should show site sites source sources such than that the their them then there these they this those through to units use used using was we were what when where which who whose why will with would you your consulted citation citations conversation thread chat').split(' '));
const sentences = new Intl.Segmenter('en', {granularity: 'sentence'});
const tokens = text => text.toLowerCase().match(/[\p{L}\p{N}]+/gu) ?? [];
const labelTokens = text => tokens(text.replace(/(?<=\d)(?=\p{L})|(?<=\p{L})(?=\d)/gu, ' '));
const numbered = words => words.flatMap((word, index) => /^\p{L}{3,}$/u.test(word)
  && !STOP.has(word) && /^\d+$/.test(words[index + 1]) ? [[word, words[index + 1]]] : []);

export function explicitEarlierQuestion(messages) {
  const current = messages.findLast(message => message.source.kind === 'user');
  const text = current?.content.filter(block => block.type === 'text')
    .map(block => block.text).join('\n');
  if (!text || text.length > MAX_QUESTION) return;
  const request = text.split(/\n\s*\n|(?<=[.!?])\s+/).some(part => EARLIER.test(part)
    && SOURCE.test(part) && REQUEST.test(part) && (SHARED.test(part) || /\breuse\b/i.test(part)));
  if (request) return text;
}

function matching(text, wanted) {
  const words = new Set(tokens(text));
  const prefixes = new Map();
  for (const word of words) {
    if (word.length < 5) continue;
    const prefix = word.slice(0, 5);
    prefixes.set(prefix, [...(prefixes.get(prefix) ?? []), word.length]);
  }
  return wanted.map(term => {
    if (words.has(term)) return 1;
    const lengths = term.length >= 5 && prefixes.get(term.slice(0, 5));
    return lengths && lengths.some(length => Math.abs(length - term.length) <= 3) ? 0.6 : 0;
  });
}

function contradicts(labels, wanted) {
  return wanted.some(([label, number]) => labels.some(pair => pair[0] === label)
    && !labels.some(pair => pair[0] === label && pair[1] === number));
}

function passageCandidates(sources, wanted, named, signal) {
  const candidates = [];
  for (const source of sources) {
    signal?.throwIfAborted();
    const {hostname, pathname} = new URL(source.url);
    const label = labelTokens(hostname + ' ' + pathname);
    if (contradicts(numbered(label), named)) continue;
    const sourceWeight = matching(label.join(' '), wanted).reduce((score, match) => score + match * 0.4, 0);
    for (const piece of source.pieces) for (const line of piece.split('\n')) {
      // Huge unbroken blocks and link listings are poor excerpt candidates.
      if (line.length < 30 || line.length > 8000 || /^\s*\[/.test(line)) continue;
      for (const {segment} of sentences.segment(line)) {
        const excerpt = segment.trim();
        if (excerpt.length < 30 || excerpt.length > MAX_EXCERPT) continue;
        const matches = matching(excerpt, wanted);
        if (!matches.some((hit, index) => hit === 1 && /\p{L}/u.test(wanted[index]))
            || matches.filter(Boolean).length < 2 || contradicts(numbered(labelTokens(excerpt)), named)) continue;
        candidates.push({origin: source.origin, excerpt, matches, sourceWeight});
      }
    }
  }
  return candidates;
}

export function earlierEvidence(sources, question, signal) {
  const wanted = [...new Set(tokens(question).filter(word => word.length > 1 && !STOP.has(word)))].slice(0, MAX_QUERY_WORDS);
  if (wanted.length < 2) return;
  const candidates = passageCandidates(sources, wanted, numbered(labelTokens(question)), signal);
  const frequency = wanted.map(() => 0);
  for (const {matches} of candidates) {
    for (let i = 0; i < matches.length; i++) if (matches[i]) frequency[i]++;
  }
  const weights = frequency.map(count => count ? Math.log1p(candidates.length / count) : 0);
  let best, bestScore = 0;
  for (const candidate of candidates) {
    const score = candidate.matches.reduce((total, match, i) => total + weights[i] * match, candidate.sourceWeight);
    if (score > bestScore) {
      best = candidate;
      bestScore = score;
    }
  }
  if (best) return {...best.origin, excerpt: best.excerpt};
}
