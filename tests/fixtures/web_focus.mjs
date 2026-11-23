// Native fetch/render/retain runs against an owned and deterministic source.
import {createHash} from 'node:crypto';
import {appendFileSync} from 'node:fs';

export const inject = ['web', 'tools'];
export function apply(ctx, config) {
  ctx.web.registerFetchProvider({id: 'qode-fixture-web-focus', available: () => true,
    async fetch(request, signal) {
      signal?.throwIfAborted();
      const padding = 'Archival margin. '.repeat(1200);
      if (request.url === config.sectionsUrl + '#estuary') {
        const sections = ['North', 'Central', 'Coastal'].map(name => '<h2>' + name + ' field report</h2>'
          + '<p>The ' + name + ' field site recorded stable runoff over the summer.</p>');
        const content = '<main>' + sections.join('') + '<p>' + padding.repeat(3) + '</p><!--'
          + 'x'.repeat(205000) + '--><section id="estuary"><p>The estuary logger records chloride at high tide.</p></section></main>';
        return {url: request.url, statusCode: 200, truncated: false, body: {kind: 'html', content}};
      }
      if (request.url === config.sectionsUrl + '#central') {
        const content = '<p>Native preview.</p><!--' + 'x'.repeat(205000)
          + '--><section id="central"><p>The Central field site recorded stable runoff over the summer.</p></section>';
        return {url: request.url, statusCode: 200, truncated: false, body: {kind: 'html', content}};
      }
      if (request.url === config.sectionsUrl) {
        const sections = ['North', 'Central', 'South'].map(name =>
          '<h2>' + name + '</h2><p>The ' + name + ' field site recorded stable runoff over the summer.</p>');
        const content = '<main><p>' + padding.repeat(2) + '</p>' + sections.join('') + '<p>' + padding.repeat(2) + '</p></main>';
        return {url: request.url, statusCode: 200, truncated: false, body: {kind: 'html', content}};
      }
      if (request.url === config.tableUrl) {
        const content = '<main><p>' + padding + '</p><h3>Segment comparison</h3>'
          + '<table><tr><td>Millions</td><td>2025</td><td></td><td>2024</td></tr>'
          + '<tr><td>Freight operations</td><td></td><td></td><td></td></tr>'
          + '<tr><td>Revenue</td><td>72,419</td><td></td><td>53,909</td></tr>'
          + '<tr><td>Passenger operations</td><td></td><td></td><td></td></tr>'
          + '<tr><td>Revenue</td><td>14,201</td><td></td><td>10,001</td></tr></table>'
          + '<p>Notes to the segment table.</p><p>' + padding;
        return {url: request.url, statusCode: 200, truncated: true, body: {kind: 'html', content}};
      }
      if (request.url !== config.url) throw new Error('Unexpected fixture URL');
      // Both native spill thresholds would be crossed if mounted together.
      const content = '<title>Public archive</title><main><p>' + padding.repeat(3) + '</p>'
        + '<p>' + config.fact + '</p><h2><a href="/research/method">Records and methodology</a></h2>'
        + '<p>Calibration constants and traceable baseline measurement criteria are described here.</p>'
        + '<script>CALIBRATION_SCRIPT_MARKER</script>'
        + '<p>' + padding.repeat(3) + '</p></main>';
      return {url: request.url, statusCode: 200, truncated: false, body: {kind: 'html', content}};
    },
  });
  ctx.on('tools/post-execute', (exec, result, next) => {
    if (exec.name === 'web_fetch' && [config.url, config.sectionsUrl + '#estuary'].includes(exec.arguments.url) && !result.isError) {
      const canonical = result.content[0].text;
      appendFileSync(config.digests, createHash('sha256').update(canonical).digest('hex') + '\n');
    }
    return next();
  });
}
