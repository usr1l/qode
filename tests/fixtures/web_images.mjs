// Controlled HTML goes through the native web_fetch formatter and spill policy.
// No network requests, model inference, or permission changes occur here.
import {appendFileSync} from 'node:fs';
export const source = 'https://example.test/boxscore/2026-11-07';
export const logo = 'data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR4nGOQmHTlPwAEwgJ+pmn+GgAAAABJRU5ErkJggg==';
export const html = '<h1>Controlled full game box score</h1><p>Game date: 2026-11-07</p>'
  + '<table><thead><tr><th>Player</th><th>PTS</th><th>REB</th><th>AST</th></tr></thead><tbody>'
  + Array.from({length: 24}, (_, i) => `<tr><td>Player${String(i + 1).padStart(2, '0')}</td><td>${i + 7}</td><td>${i % 8}</td><td>${i % 5}</td></tr>`).join('')
  + '</tbody></table><p>All 24 players are included above.</p>'
  + Array.from({length: 100}, (_, i) => `<p><img alt="Team logo ${i}" src="${logo}"></p>`).join('')
  + '<p>Source date: 2026-11-07. Complete table: 24 players.</p>';
export const inject = ['web', 'tools'];
export function apply(ctx, config) {
  ctx.web.registerFetchProvider({id: 'qode-fixture-images', available: () => true,
    async fetch(request, signal) {
      signal?.throwIfAborted();
      if (request.url !== source) throw new Error('Unexpected fixture URL');
      return {url: source, statusCode: 200, body: {kind: 'html', content: html}, truncated: false};
    }});
  ctx.on('tools/result', (exec, result) => {
    if (exec.name === 'web_fetch') appendFileSync(config.path,
      JSON.stringify({value: result.value, content: result.content, isError: result.isError}) + '\n');
  });
}
