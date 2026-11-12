// An explicitly selected native provider uses only this test's owned body file.
// It never accesses the Internet, model state or arbitrary source-derived paths.
import {appendFileSync, readFileSync} from 'node:fs';
export const inject = ['web', 'tools'];
export function apply(ctx, config) {
  const write = (name, value) => appendFileSync(config.root + '/' + name, JSON.stringify(value) + '\n');
  if (config.mode === 'denied') ctx.tools.guard(exec =>
    exec.name === 'web_fetch' ? 'SCOREBOARD_NATIVE_GUARD_DENIED' : undefined);
  ctx.web.registerFetchProvider({id: 'qode-fixture-scoreboards', available: () => true,
    async fetch(request, signal) {
      signal?.throwIfAborted();
      if (request.url !== config.url) throw new Error('Unexpected controlled scoreboard URL');
      write('scoreboard-fetches.jsonl', {url: request.url});
      return {url: request.url, statusCode: 200, body: {kind: 'text', content: readFileSync(config.body, 'utf8')},
        truncated: config.mode === 'truncated'};
    }});
  // This observer reaches the original immutable render before outer retention.
  ctx.on('tools/post-execute', async (exec, result, next) => {
    const decision = await next();
    if (exec.name === 'web_fetch') write('scoreboard-canonical.jsonl',
      {value: result.value, content: result.content, isError: result.isError});
    return decision;
  });
  // This observer remains within its native plugin scope. The actual next
  // model request, recorded by the Python fixture, owns final preview evidence.
  ctx.on('tools/post-execute', async (exec, result, next) => {
    const decision = await next();
    if (exec.name === 'web_fetch') write('scoreboard-decisions.jsonl',
      {kind: decision.kind, content: decision.content ?? result.content});
    return decision;
  }, {prepend: true});
}
