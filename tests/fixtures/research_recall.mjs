// Controlled first-party fetch seam. Unrecognized URLs fail before leaving it.
export const inject = ['web'];
export function apply(ctx, config) {
  ctx.web.registerFetchProvider({id: 'qode-fixture-recall', available: () => true,
    async fetch(request, signal) {
      signal?.throwIfAborted();
      if (request.url !== config.url) throw new Error('Unexpected fixture URL');
      return {url: request.url, statusCode: 200, truncated: false,
        body: {kind: 'text', content: config.text}};
    },
  });
}
