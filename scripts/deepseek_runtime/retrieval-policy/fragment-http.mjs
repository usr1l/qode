// Only an explicit element fragment needs a larger native response for local seeking.
import {createRequire} from 'node:module';
import {pathToFileURL} from 'node:url';

export const DEFAULT_BODY_CHARS = 200000;
export const FRAGMENT_BODY_CHARS = 1500000;
export const inject = ['web'];

export function elementFragment(requested, effective = requested) {
  if (typeof requested !== 'string' || typeof effective !== 'string') return;
  try {
    const url = new URL(requested);
    if (!['https:', 'http:'].includes(url.protocol) || url.username || url.password
        || url.href !== new URL(effective).href || url.hash.length > 512) return;
    const id = decodeURIComponent(url.hash.slice(1));
    if (id && !id.includes(':~:') && !/[\s\x00-\x1f\x7f]/u.test(id)) return id;
  } catch { /* The native provider handles invalid URL errors. */ }
}

export async function apply(ctx, config) {
  const require = createRequire(config.runtimePackage);
  const {HttpFetchProvider} = await import(pathToFileURL(require.resolve('@deepseek-ai/dsh-web-fetch-http')));
  ctx.web.registerFetchProvider({
    id: 'qode-fragment-http',
    available: () => true,
    async fetch(request, signal) {
      const native = ctx.web.fetchProviders.get('http');
      if (!elementFragment(request.url)) return native.fetch(request, signal);
      const limits = {...native.limits, maxBodyChars: FRAGMENT_BODY_CHARS};
      const scoped = new HttpFetchProvider(limits, native.resolveAddresses);
      const page = await scoped.fetch(request, signal);
      if (page.body.content.length <= DEFAULT_BODY_CHARS || page.statusCode === 200
          && !page.truncated && page.body.kind === 'html' && elementFragment(request.url, page.url)) return page;
      return {...page, truncated: true, body: {...page.body, content: page.body.content.slice(0, DEFAULT_BODY_CHARS)}};
    },
  });
}
