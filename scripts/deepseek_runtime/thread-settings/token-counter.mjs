// Private read-only endpoint. Return no payload replacement and log no content.
export function tokenCounter(config, warn) {
  const endpoint = new URL(config.endpoint + '/token-count');
  if (endpoint.protocol !== 'http:' || endpoint.hostname !== '127.0.0.1'
      || endpoint.pathname !== '/v1/token-count' || endpoint.search || endpoint.hash
      || typeof config.token !== 'string' || config.token.length < 32)
    throw Error('Invalid private token counter configuration.');
  return async (wire, signal) => {
    signal?.throwIfAborted();
    const body = JSON.stringify({wire});
    if (Buffer.byteLength(body) > 4 * 1024 * 1024 - 256) {
      warn('Exact token count unavailable: REQUEST_TOO_LARGE; using native estimation.');
      return null;
    }
    let response, value;
    try {
      response = await fetch(endpoint, {method: 'POST', headers: {
        'Content-Type': 'application/json', 'X-Qode-Token-Count': config.token},
        body, signal: AbortSignal.any([signal ?? new AbortController().signal, AbortSignal.timeout(14000)])});
      if (!response.ok) throw Error('COUNT_ROUTE_FAILED');
      const bytes = await response.text();
      if (Buffer.byteLength(bytes) > 4096) throw Error('COUNT_RESPONSE_TOO_LARGE');
      value = JSON.parse(bytes);
    } catch {
      signal?.throwIfAborted();
      warn('Exact token count unavailable: COUNTER_UNAVAILABLE; using native estimation.');
      return null;
    }
    signal?.throwIfAborted();
    if (value.status === 'stale' || value.status === 'cancelled')
      throw Error('Model changed or token count was cancelled before dispatch. Send the message again.');
    if (value.status === 'counted') {
      if (!Number.isSafeInteger(value.input_tokens) || value.input_tokens < 0
          || !Number.isSafeInteger(value.context_tokens) || value.context_tokens <= 0
          || typeof value.model !== 'string' || !/^[a-f0-9]{64}$/.test(value.template_sha256))
        throw Error('Invalid exact token count response.');
      return value;
    }
    warn('Exact token count unavailable: '
      + (value.status === 'unsupported' ? 'UNVERIFIED_PROJECTION' : 'SDK_UNAVAILABLE')
      + '; using native estimation.');
    return null;
  };
}
