// Reuse the pinned runtime's platform-aware browser handoff without mounting it.
import {pathToFileURL} from 'node:url';
import {join} from 'node:path';
const [runtime, url] = process.argv.slice(2);
if (!/^http:\/\/127\.0\.0\.1(?::\d+)?\/\?token=[A-Za-z0-9_-]{16,512}$/.test(url)) throw Error('Invalid local browser URL');
const {internals} = await import(pathToFileURL(join(runtime, '@deepseek-ai/dsh-web-app/lib/index.js')));
await internals.openBrowser(url);
