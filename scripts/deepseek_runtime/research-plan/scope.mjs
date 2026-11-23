import {isSynthesisOfEarlierSources, splitSuppliedDocument} from '../research-recall/research-passages.mjs';

export const MAX_RESEARCH_REQUEST = 6000;

function compoundRequest(text) {
  // Consider follow-up bullets in the request. Quoted passages and fenced code
  // do not supply research instructions.
  const unquoted = text.split(/^\s*(?:```|~~~|>)/m, 1)[0];
  const paragraphs = unquoted.split(/\r?\n[ \t]*\r?\n/);
  const directions = /^\s*(?:[-*]\s|\d+[.)]\s|(?:source(?: url)?\s*:?\s*)?https?:\/\/|(?:(?:then|please)\s+)?(?:find|research|audit|investigate|look|verify|compare|review|read|check|determine|give|use|cite|summari[sz]e|calculate|which|what|when|where|how|did|does)\b)/i;
  const request = paragraphs.filter((paragraph, index) => index === 0 || directions.test(paragraph)).join('\n');
  const urls = new Set(request.match(/https?:\/\/[^\s<>]+/gi));
  const explicitResearch = /\b(?:research|investigat\w*|literature review)\b/i.test(request);
  const review = /\b(?:find|look up|verify|compare|review|read|check|determine|synthesi[sz]\w*|summari[sz]\w*|cross[- ]check)\b/i.test(request);
  const material = /\b(?:sources?|evidence|studies|papers?|documents?|reports?|releases?|publications?|citations?)\b/i.test(request);
  const breadth = /\b(?:each|multiple|across|comprehensive|in[- ]depth|deep|all|literature|reconcile|conflict\w*|systematic|questions)\b/i.test(request);
  const localSources = /\b(?:source files?|source code)\b/i.test(request);
  // A direct citation request can establish research intent in a calculation
  // or chronology. Match the directive at the beginning of its clause.
  const citesSources = /(?:^|[.!?;,\n]|\band\b)\s*(?:please\s+)?(?:cite|link to)\b[^.!?\n]{0,72}\b(?:sources|reports|records|studies|papers|releases|statements|publications)\b/i.test(request);
  return urls.size >= 3 && (explicitResearch || review)
    || breadth && (explicitResearch || !localSources && (review && material || citesSources));
}

export function researchIntent(text) {
  const document = splitSuppliedDocument(text);
  const request = (document?.request ?? text).slice(0, MAX_RESEARCH_REQUEST);
  const compound = compoundRequest(request);
  const evidenceInstallment = document?.source && !compound && (!request
    || /\b(?:wait for|save for|keep for) (?:the |our )?(?:final|later) (?:synthesis|report|comparison)\b/i.test(request));
  const continues = isResearchContinuation(request) || Boolean(evidenceInstallment)
    || (!document && isSynthesisOfEarlierSources(request));
  return {request, continues, compound};
}

export function isLongResearchRequest(text) {
  return researchIntent(text).compound;
}

export function isResearchContinuation(text) {
  return /^(?:please\s+)?(?:continue|resume|finish|pick up)(?:\s+(?:(?:the|this|our|that)\s+)?(?:same\s+)?(?:research|investigation|source review|analysis|plan))?(?:\s+(?:where we left off|from earlier))?[.!]?$/i.test(text);
}
