// Native fetch/render/retain runs against an owned and deterministic source.
export const inject = ['web'];
export function apply(ctx, config) {
  ctx.web.registerFetchProvider({id: 'qode-fixture-web-focus', available: () => true,
    async fetch(request, signal) {
      signal?.throwIfAborted();
      if (request.url !== config.url) throw new Error('Unexpected fixture URL');
      const padding = 'Archival margin. '.repeat(1200);
      const content = '<title>Public archive</title><main><p>' + padding + '</p>'
        + '<p>' + config.fact + '</p><h2><a href="/research/method">Records and methodology</a></h2>'
        + '<p>Calibration constants and traceable baseline measurement criteria are described here.</p>'
        + '<script>CALIBRATION_SCRIPT_MARKER</script>'
        + '<p>' + padding + '</p></main>';
      return {url: request.url, statusCode: 200, truncated: false, body: {kind: 'html', content}};
    },
  });
}
