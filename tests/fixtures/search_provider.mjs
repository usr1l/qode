// Controlled native HTTP provider. No public network or browser access.
export const inject = ['web'];
export function apply(ctx) {
  ctx.web.registerFetchProvider({id: 'qode-fixture-http', available: () => true,
    async fetch(request, signal) {
      signal?.throwIfAborted();
      const url = new URL(request.url);
      if (url.hostname === 'www.bing.com') {
        if (url.searchParams.get('q')?.startsWith('FAIL_SEARCH_FIXTURE'))
          return {url: request.url, statusCode: 429, body: {kind: 'text', content: 'Rate limited'}, truncated: false};
        return {url: request.url, statusCode: 200, body: {kind: 'text', content:
          '<rss version="2.0"><channel><item><title>Controlled basketball schedule</title>'
          + '<link>https://example.test/schedule</link><description>SEARCH_SOURCE_FIXTURE</description>'
          + '</item></channel></rss>'}, truncated: false};
      }
      if (url.hostname === 'example.test' && /^\/records\/\d+$/.test(url.pathname))
        return {url: request.url, statusCode: 200, body: {kind: 'text',
          content: 'Verified record ' + url.pathname.split('/').at(-1) + '.'}, truncated: false};
      if (request.url === 'https://example.test/schedule')
        return {url: request.url, statusCode: 200, body: {kind: 'html', content:
          '<h1>PAGE SOURCE FIXTURE</h1><p>Controlled schedule</p><script>SECRET_SCRIPT</script>'}, truncated: false};
      throw new Error('Unexpected fixture fetch: ' + request.url);
    }});
}
