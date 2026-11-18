// Enable the checklist after a compound research request enters the native log.
// An ordinary lookup can proceed without a separate planning tool call.
export function isLongResearchRequest(text) {
  const urls = new Set(text.match(/https?:\/\/[^\s<>]+/gi));
  const [request] = text.split(/\r?\n[ \t]*\r?\n/, 1);
  const explicitResearch = /\b(?:research|investigat\w*|literature review)\b/i.test(request);
  const review = /\b(?:find|look up|verify|compare|review|read|check|determine|synthesi[sz]\w*|summari[sz]\w*|cross[- ]check)\b/i.test(request);
  const material = /\b(?:sources?|evidence|studies|papers?|documents?|reports?|publications?)\b/i.test(request);
  const breadth = /\b(?:each|multiple|across|comprehensive|in[- ]depth|deep|all|literature|reconcile|conflict\w*|systematic)\b/i.test(request);
  const localSources = /\b(?:source files?|source code)\b/i.test(request);
  return urls.size >= 3 && (explicitResearch || review)
    || breadth && (explicitResearch || review && material && !localSources);
}

export function isResearchContinuation(text) {
  return /^(?:please\s+)?(?:continue|resume|finish|pick up)(?:\s+(?:(?:the|this|our|that)\s+)?(?:same\s+)?(?:research|investigation|source review|analysis|plan))?(?:\s+(?:where we left off|from earlier))?[.!]?$/i.test(text);
}
