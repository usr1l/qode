// Select one attributed statement from a short original user paragraph. Never
// derive an authorization or current policy from a historical checkpoint.
const sentences = new Intl.Segmenter('en', {granularity: 'sentence'});
const maxQuote = 640;
const maxMessage = 4096;
const maxParagraphs = 8;
const markup = /[\r\n`"“”<>{}|;:?!]|(?:^|\s)['‘]|(?:^|\s)(?:[#*>]|-{2,})/u;
const excludedContext = [
  /\b(?:if|suppos(?:e|ing)|imagine|pretend|perhaps|maybe|might|could|would|hypothetical(?:ly)?|hypothesis)\b/i,
  /\b(?:example|sample|template|transcript|excerpt|rehearsal|quote[d]?|quoting|reported(?:ly)?|allegedly|said|says|wrote)\b/i,
  /\b(?:used to|previously|no longer|revok\w*|rescind\w*|withdraw\w*|supersed\w*|cancel\w*|disregard|ignore|never mind|scratch that|once asked)\b/i,
  /\b(?:for|in) (?:this|the next) (?:reply|answer|turn)\b/i,
];
const permission = /\b(?:i (?:(?:now|hereby|already|have) )*(?:approved?|authorized?|permit(?:ted)?|allow(?:ed)?|grant(?:ed)?|waiv(?:e|ed))|you (?:may|can|are (?:allowed|permitted|authorized) to)|go (?:right )?ahead)\b/i;
const approvalGate = /\b(?:until|unless|before) I (?:approve|authorize|confirm|sign off)(?:\b|$)/gi;
const change = /^(?:On (?:[a-z]{3,9} \d{1,2}(?:,? \d{4})?|\d{4}-\d{2}-\d{2}|\d{1,2}\/\d{1,2}(?:\/\d{2,4})?),? )?I (moved|changed|revised|updated|switched|rescheduled) (.{1,96}?) from (.{1,96}?) to (.{1,96}?)(?:,? (?:because|due to|so that) .+)?[.]?$/i;
const scheduled = /\b(?:deadline|date|time|slot|meeting|appointment|milestone|schedule|inspection|handover|delivery|window|target)\b/i;
const vague = /^(?:(?:the|this|that|my|our|your) )?(?:it|this|that|things?|stuff|something|anything|everything|other|same|unknown|tbd|later|earlier|somewhere|elsewhere|plan|do (?:it|so|that)|go ahead|proceed|continue|follow (?:it|that))\.?$/i;
const direct = /^(?:please )?(?:do not|don['’]t|never|you must(?: not)?|you (?:are required|are forbidden) to|I (?:require|forbid|prohibit)) (.+)$/i;
const approvalRequest = /^(?:please )?(?:get|obtain|wait for|secure|require) (?:my|our|the owner's) (?:written |explicit |prior )?(?:approval|consent|confirmation|permission|sign-off) (?:before|for|to) (.+)$/i;
const nothingBeforeApproval = /^[a-z]+ nothing (?:until|unless|before) I (?:approve|authorize|confirm|sign off)\b/i;
const negativeObject = /^(?:book|reserve|order|schedule|send|publish|release|transfer|delete|buy|purchase|issue|make|change) no (.+)$/i;

function statedChange(sentence) {
  const match = change.exec(sentence);
  if (!match) return;
  const [, verb, topic, oldValue, newValue] = match;
  if ([topic, oldValue, newValue].some(part => vague.test(part) || !/[\p{L}\p{N}]/u.test(part))
      || oldValue.toLowerCase() === newValue.toLowerCase()
      || verb.toLowerCase() === 'moved' && !scheduled.test(topic)) return;
  return {kind: 'user-correction', topic, oldValue, newValue};
}

function bindingRequirement(sentence) {
  if (nothingBeforeApproval.test(sentence)) return true;
  const object = (direct.exec(sentence) ?? approvalRequest.exec(sentence) ?? negativeObject.exec(sentence))?.[1];
  return !!object && !vague.test(object) && !/^(?:be|have been)\b/i.test(object) && /[\p{L}\p{N}]/u.test(object);
}

// Only independently declarative background may surround a selected paragraph.
// An exception or reason can invalidate the meaning of a quote even across a blank line.
const links = [
  /\b(?:this|that|these|those|it|its|they|them|otherwise|instead|however|but|except(?:ion)?|unless|until|before|after|when|while|only)\b/i,
  /\b(?:because|since|therefore|reason|due to|subject to|provided|condition|scope|rule|requirement|restriction|appl(?:y|ies)|must|shall|should|may|can|need(?:s)?)\b/i,
  /\b(?:approval|approved?|consent|authorized?|authorization|permission|permit(?:s|ted)?|grant(?:ed|s)?|waiv(?:e|ed|er)|exempt(?:ion)?|lift(?:ed)?|provisional|temporary|now|effective)\b/i,
  /\b(?:changed?|switch(?:ed)?|correction|updated?|replac(?:e|es|ed))\b/i,
];
const declarative = /^(?:the|a|an|our|each|several|both|all|some|one|two|three)\s+.+?\s+(?:is|are|was|were|has|have|had|contains?|includes?|holds?|lists?|[a-z]+ed)\b/i;
const stopTerms = new Set('about after again before could from have into must only shall should that their them then there these they this those through until were which with would your'.split(' '));
const terms = text => (text.toLowerCase().match(/[a-z0-9]+/g) ?? []).filter(word => word.length > 3 && !stopTerms.has(word));

function analyzeParagraph(quote) {
  const ref = /[.] +This (?:replaces|corrects) (msg:(0|[1-9]\d*))[.]$/i.exec(quote);
  if (ref && !Number.isSafeInteger(Number(ref[2]))) return;
  // A colon can only occur in the one explicit terminal predecessor reference.
  const prose = ref ? quote.slice(0, ref.index + 1) : quote;
  if (markup.test(prose) || excludedContext.some(pattern => pattern.test(prose)) || permission.test(prose.replace(approvalGate, ''))) return;
  const parts = [...sentences.segment(prose)].map(({segment}) => segment.trim());
  let record;
  for (const sentence of parts) {
    const candidate = statedChange(sentence) ?? (bindingRequirement(sentence) ? {kind: 'user-constraint'} : undefined);
    if (!candidate) continue;
    if (record || quote.length > maxQuote || parts.length > 3) return;
    record = candidate;
  }
  if (ref && record?.kind !== 'user-correction') return;
  if (record) return {record: {...record, quote, ...(ref ? {predecessor: ref[1].toLowerCase()} : {})}};
  if (!parts.every(sentence => declarative.test(sentence) && sentence.endsWith('.')) || links.some(pattern => pattern.test(prose))) return;
  return {background: terms(prose)};
}

export function userCheckpointConstraint(message) {
  if (message?.role !== 'user' || message.source?.kind !== 'user' || message.content?.length !== 1) return;
  const block = message.content[0];
  if (block?.type !== 'text' || typeof block.text !== 'string' || block.text.length > maxMessage) return;
  if (/(?:^|\n)(?: {4}|\t|[ \t]*[-+*#>] )/.test(block.text)) return;
  const paragraphs = block.text.trim().split(/(?:\r?\n[ \t]*){2,}/);
  if (paragraphs.length > maxParagraphs) return;
  let record;
  const background = new Set();
  for (const paragraph of paragraphs) {
    const result = analyzeParagraph(paragraph.trim());
    if (!result || (result.record && record)) return;
    if (result.record) record = result.record;
    else for (const word of result.background) background.add(word);
  }
  if (!record) return;
  if (paragraphs.length > 1 && (!record.quote.endsWith('.') || terms(record.quote).some(word => background.has(word)))) return;
  return record;
}
