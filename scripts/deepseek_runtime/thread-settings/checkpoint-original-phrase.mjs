// A request to consult originals can describe an object exactly while sharing
// few other words with its source. Accept only a bounded terminal noun phrase.
import {excerptAt} from './checkpoint-passages.mjs';

const descriptor = /\b(?:on|in|of|from|about|for|under|inside) (?:the|an?) ([\p{L}\p{N}-]+(?: [\p{L}\p{N}-]+){2,5})\?$/iu;
const consult = /^(?:please )?(?:check|consult|search|read|look (?:in|at)) (?:the |our )?(?:original|previous|earlier) (?:conversation|transcript|messages?|sources?|records?|notes?|discussion|history)(?: if (?:needed|necessary))?[.!]?(?:\s+(?:return|give|provide|reply with) only (?:the |an? )?[\p{L}-]+[.!]?)?$/iu;
const generic = new Set(('a an the and of in on for to from by with as or ' +
  'original previous earlier last first old new current final exact actual requested required correct ' +
  'answer response result output format formatting field identifier code reference value number ' +
  'instructions instruction conversation transcript message messages text source sources information ' +
  'record records question request').split(' '));
const correction = /\b(?:change[ds]?|correct(?:ion|ed)|supersed(?:e[sd]?|ing)|replac(?:e[sd]?|ing)|revis(?:ed|ion)|retract(?:ed|ion)|updated?|no longer|instead|rescheduled|postponed)\b/i;
const unspecified = /^(?:(?:a |one )?correction\b|(?:this|that|it|actually|instead|use)\b|(?:the )?(?:value|number|code|identifier|reference)\b)/i;

export function requestedOriginalPhrase(question) {
  if (question.length > 2048) return;
  const parts = question.trim().split('?');
  if (parts.length !== 2 || !consult.test(parts[1].trim())) return;
  const topic = parts[0].trim();
  if (!/^(?:who|what|when|where|which|how)\b/i.test(topic) || /[.!;\n]/.test(topic)) return;
  if (/\b(?:except|excluding|instead|ignore|unlike|compare|without|rather than|different from|other than)\b/i.test(topic)) return;
  const literal = descriptor.exec(topic + '?')?.[1];
  if (!literal || literal.length > 160) return;
  const words = literal.toLowerCase().split(' ');
  if (words.some(word => !/^[\p{L}\p{N}][\p{L}\p{N}-]*$/u.test(word))) return;
  const anchors = new Set(words.filter(word => word.length > 1 && !generic.has(word)));
  if (anchors.size < 2) return;
  return {words, anchors};
}

export function originalPhrasePassage(originals, {words, anchors}) {
  // The descriptor grammar admits letters, digits and hyphens only.
  const literal = new RegExp('(?<![\\p{L}\\p{N}_-])' + words.join(' +') + '(?![\\p{L}\\p{N}_-])', 'giu');
  let found;
  for (const original of originals) {
    for (const match of original.text.matchAll(literal)) {
      if (found || correction.test(original.text)) return [];
      found = {...original, ...excerptAt(original.text, Math.max(0, match.index - 120))};
    }
  }
  if (!found) return [];

  for (const original of originals) {
    if (original.seq === found.seq) continue;
    if (found.locator && original.locator?.file_path === found.locator.file_path) return [];
    const words = new Set(original.text.toLowerCase().match(/[\p{L}\p{N}][\p{L}\p{N}-]*/gu));
    const shared = [...anchors].filter(word => words.has(word)).length;
    if (shared >= 2) return [];
    if (original.seq > found.seq && correction.test(original.text) &&
        (shared || unspecified.test(original.text.trim()) || new RegExp('\\bmsg:' + found.seq + '\\b').test(original.text))) return [];
  }
  return [{...found, matchedOriginalPhrase:true}];
}
