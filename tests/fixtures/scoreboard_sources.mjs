// Controlled RSS transport and observers only. No public network or models.
import {appendFileSync} from 'node:fs';
export const inject = ['web', 'tools'];
export function apply(ctx, config) {
  const write = (name, value) => appendFileSync(config.root + '/' + name, JSON.stringify(value) + '\n');
  const rss = '<rss version="2.0"><channel>' + Array.from({length: 8}, (_, index) =>
    `<item><title>Original engine hit ${index + 1}</title><link>https://engine.example.test/nba/${index + 1}</link>`
    + `<description>ORIGINAL_RSS_${index + 1} ${'original content '.repeat(120)}</description></item>`).join('')
    + '</channel></rss>';
  if (config.mode === 'denied') ctx.tools.guard(exec =>
    exec.name === 'web_search' ? 'SCOREBOARD_SOURCE_NATIVE_GUARD_DENIED' : undefined);
  ctx.web.registerFetchProvider({id: 'qode-fixture-scoreboard-sources', available: () => true,
    async fetch(request, signal) {
      signal?.throwIfAborted();
      const url = new URL(request.url);
      if (url.hostname !== 'www.bing.com' || url.searchParams.get('format') !== 'rss')
        throw new Error('Unscripted fetch is forbidden in this controlled fixture');
      write('source-rss.jsonl', {url: request.url, body: rss});
      return {url: request.url, statusCode: config.mode === 'failure' ? 429 : 200,
        body: {kind: 'text', content: rss}, truncated: false};
    }});
  ctx.on('tools/post-execute', async (exec, result, next) => {
    const decision = await next();
    if (exec.name === 'web_search') write('source-canonical.jsonl',
      {value: result.value, content: result.content, isError: result.isError});
    return decision;
  });
  ctx.on('tools/result', (exec, result) => {
    if (exec.name === 'web_search') write('source-final.jsonl',
      {value: result.value, content: result.content, isError: result.isError});
  });
}
