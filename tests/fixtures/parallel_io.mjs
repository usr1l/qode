// Test-only fetch provider for one owned localhost server. Native HTTP's private
// address policy stays intact; this provider supplies controlled cancellable I/O.
export const inject = ['web'];
export function apply(ctx, config) {
  const origin = new URL(config.origin).origin;
  ctx.web.registerFetchProvider({id: 'qode-fixture-parallel', available: () => true,
    async fetch(request, signal) {
      const url = new URL(request.url);
      if (url.origin !== origin) throw new Error('Unexpected controlled I/O origin.');
      const response = await fetch(url, {signal, redirect: 'error'});
      return {url: request.url, statusCode: response.status,
        body: {kind: 'text', content: await response.text()}, truncated: false};
    }});
}
