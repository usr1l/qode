// Controlled first-party fetch seam. Unrecognized URLs fail before leaving it.
import {appendFileSync} from 'node:fs';

export const inject = ['web'];
export function apply(ctx, config) {
  ctx.web.registerFetchProvider({id: 'qode-fixture-recall', available: () => true,
    async fetch(request, signal) {
      signal?.throwIfAborted();
      if (!Object.hasOwn(config.sources, request.url)) throw new Error('Unexpected fixture URL');
      return {url: request.url, statusCode: 200, truncated: false,
        body: {kind: 'text', content: config.sources[request.url]}};
    },
  });
  if (config.trace) ctx.on('session/event', (_session, event) => {
    if (event.type !== 'user/message') return;
    const kind = event.data.source.kind;
    if (!['user', 'qode-active-research-request'].includes(kind)) return;
    appendFileSync(config.trace, JSON.stringify({kind, seq: event.seq, sources: event.sourceEventSeqs}) + '\n');
  });
}
