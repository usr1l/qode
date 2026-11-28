// Select one attributed statement from a short original user paragraph. Never
// derive an authorization or current policy from a historical checkpoint.
const sentences = new Intl.Segmenter('en', {granularity: 'sentence'});
const maxQuote = 640;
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

export function userCheckpointConstraint(message) {
  if (message?.role !== 'user' || message.source?.kind !== 'user' || message.content?.length !== 1) return;
  const block = message.content[0];
  if (block?.type !== 'text' || typeof block.text !== 'string') return;
  const quote = block.text.trim();
  if (!quote || quote.length > maxQuote) return;
  const ref = /[.] +This (?:replaces|corrects) (msg:(0|[1-9]\d*))[.]$/i.exec(quote);
  if (ref && !Number.isSafeInteger(Number(ref[2]))) return;
  // A colon can only occur in the one explicit terminal predecessor reference.
  const prose = ref ? quote.slice(0, ref.index + 1) : quote;
  if (markup.test(prose) || excludedContext.some(pattern => pattern.test(prose)) || permission.test(prose.replace(approvalGate, ''))) return;
  const parts = [...sentences.segment(prose)];
  if (parts.length > 3) return;
  let record;
  for (const {segment} of parts) {
    const s = segment.trim();
    const candidate = statedChange(s) ?? (bindingRequirement(s) ? {kind: 'user-constraint'} : undefined);
    if (!candidate) continue;
    if (record) return;
    record = candidate;
  }
  if (!record || (ref && record.kind !== 'user-correction')) return;
  return {...record, quote, ...(ref ? {predecessor: ref[1].toLowerCase()} : {})};
}
