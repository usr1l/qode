// Attribute direct user requirements to bounded source passages. Host suggestions
// never establish permission to act, or a relationship inferred from a shared date alone.
import {userCheckpointConstraint} from './checkpoint-constraints.mjs';

const sentences = new Intl.Segmenter('en', {granularity:'sentence'});
const excluded = /["“”`<>?]|(?:^|\n)\s*[#*>]|\b(?:if|hypothetical|example|template|suppose|perhaps|maybe|might|could|would|think|believe|guess|suggested|quoted|allegedly|no longer|previously|revoke\w*|cancel\w*|ignore|disregard)\b/i;
const stop = new Set(['the','a','an','my','our','your','for','of','to','at','in','on','from','and']);
const words = text => text.toLowerCase().match(/[\p{L}\p{N}]+/gu) ?? [];
const isUser = m => m?.role === 'user' && m.source?.kind === 'user';
const seq = id => Number(id.slice(4));
const bounded = text => text?.trim() && text.length <= 640;
const grant = /^(?:I (?:now |hereby )?(?:approve|authori[sz]e|permit)|You may now)\b/i;
const lift = /^(?:You no longer need|(?:Disregard|Ignore) my (?:earlier|previous)|I (?:withdraw|revoke|rescind) (?:my |the )(?:earlier |previous )?(?:requirement|restriction|rule|prohibition))\b/i;
const approvalAction = /\b(?:do not|don't|never) (\p{L}+)\b|\b(\p{L}+) nothing (?:until|before|unless)\b/iu;
const gated = /\b(?:until|unless|before) I (?:approve|authori[sz]e|confirm|sign off)\b/i;

const permissionWords = new Set(['i','you','may','now','hereby','approve','authorize','authorise','permit','my','your',
  'approval','permission','consent','the','to','withdraw','revoke','rescind','earlier','previous','disregard','ignore',
  'requirement','restriction','rule','instruction','no','longer','need','please','can','a','an','this','that','all']);
function scopeTerms(text) {
  return words(text).filter(term => !stop.has(term) && !permissionWords.has(term))
    .map(term => term.replace(/(ing|s)$/u,'').replace(/([bdgmnprt])\1$/u,'$1'));
}

function permissionChange(source) {
  if (!isUser(source.message) || source.message.content.length !== 1) return;
  const block = source.message.content[0];
  if (block.type !== 'text' || !bounded(block.text) || /[`"“”<>?]/.test(block.text)) return;
  for (const {segment} of sentences.segment(block.text)) {
    const clause = segment.trim();
    const permission = grant.test(clause);
    if ((!permission && !lift.test(clause)) || excluded.test(clause.replace(/^(?:Disregard|Ignore) /i,''))) continue;
    const ids = [...segment.matchAll(/\bmsg:(0|[1-9]\d*)\b/g)].map(m=>'msg:'+m[1]);
    return {seq:seq(source.id), ids, terms:scopeTerms(segment), permission};
  }
}

function released(row, changes) {
  const terms = new Set(scopeTerms(row.quote));
  const match = approvalAction.exec(row.quote);
  const action = match && scopeTerms(match[1] ?? match[2])[0];
  return changes.some(change => {
    if (change.seq <= seq(row.id)) return false;
    if (change.ids.includes(row.id)) return !change.permission;
    if (!change.terms.length || !change.terms.every(term=>terms.has(term))) return false;
    // Approving an object does not approve every action on that object.
    return !change.permission || (gated.test(row.quote) && action && change.terms.includes(action));
  });
}

function literalValue(text, value) {
  let index = -1;
  while ((index = text.indexOf(value, index + 1)) !== -1) {
    const letter = /[\p{L}\p{N}_]/u;
    if (!letter.test(text[index - 1] ?? '') && !letter.test(text[index + value.length] ?? '')) return true;
  }
  return false;
}

function priorPassage(source, change, explicit) {
  if (!isUser(source.message) || source.message.content.length !== 1) return;
  const block = source.message.content[0];
  if (block.type !== 'text' || !bounded(block.text) || excluded.test(block.text)) return;
  const prior = userCheckpointConstraint(source.message);
  if (prior?.kind === 'user-correction' && prior.newValue !== change.oldValue) return;
  const topic = words(change.topic).filter(term => !stop.has(term));
  const matches = [...sentences.segment(block.text)].filter(({segment}) => {
    if (!literalValue(segment, change.oldValue)) return false;
    if (explicit) return true;
    const terms = new Set(words(segment));
    if (topic.length && topic.every(token => terms.has(token))) return true;
    // A directly scheduled project can later be named with its field, e.g.
    // "delivery deadline". Require a specific matching project and date clause.
    const field = topic.at(-1);
    return ['deadline','date','time'].includes(field) && topic.length >= 3
      && topic.slice(0,-1).every(token => terms.has(token))
      && ['for ','by ','on ','at '].some(preposition => literalValue(segment, preposition + change.oldValue));
  });
  if (matches.length === 1) return block.text.trim();
}

function predecessor(current, change, sources, options) {
  if (change.predecessor) {
    if (seq(change.predecessor) >= seq(current.id)) return;
    const source = sources.get(change.predecessor) ?? options.earlierSource?.(change.predecessor);
    if (source?.id === change.predecessor) {
      const quote = priorPassage(source, change, true);
      if (quote) return {source, quote};
    }
    return;
  }
  // Unknown or unscanned history cannot establish a unique predecessor.
  if ((options.earlierSource && options.earlierIds === undefined) || options.unknownHistory) return;
  const ids = new Set(sources.keys());
  for (const n of options.earlierIds ?? []) {
    if (ids.size > 256) return;
    ids.add('msg:' + n);
  }
  if (ids.size > 256) return;
  let match, scanned = 0, newerConflict = -1;
  for (const id of ids) {
    if (seq(id) >= seq(current.id)) continue;
    if (!sources.has(id) && !options.earlierSource) return;
    const source = sources.get(id) ?? options.earlierSource?.(id);
    if (!source || !isUser(source.message)) continue;
    for (const block of source.message.content) {
      if (block.type !== 'text') continue;
      scanned += block.text.length;
      if (scanned > 256 * 1024) return;
      // A larger surface may contain another origin; abstain on a possible
      // collision even if the range cannot be admitted as an exact record.
      if ((source.message.content.length !== 1 || !bounded(block.text))
          && literalValue(block.text, change.oldValue)) return;
    }
    const oldChange = userCheckpointConstraint(source.message);
    if (oldChange?.kind === 'user-correction' && oldChange.topic.toLowerCase() === change.topic.toLowerCase()
        && oldChange.newValue !== change.oldValue) newerConflict = Math.max(newerConflict, seq(source.id));
    const quote = priorPassage(source, change, false);
    if (!quote) continue;
    if (match) return;
    match = {source, quote};
  }
  return match && seq(match.source.id) >= newerConflict ? match : undefined;
}

export function userRecordSuggestions(sources, options) {
  const newest = [...sources.values()].filter(s => isUser(s.message)).toReversed().slice(0,64);
  const changes = newest.map(permissionChange).filter(Boolean);
  const rows = [];
  for (const source of newest) {
    const claim = userCheckpointConstraint(source.message);
    if (!claim || (claim.kind === 'user-constraint' && released({id:source.id,quote:claim.quote},changes))) continue;
    const previous = claim.kind === 'user-correction' && predecessor(source, claim, sources, options);
    rows.push({source, claim, previous});
    if (rows.length === 3) break;
  }
  return {rows, released:row => released(row, changes)};
}
