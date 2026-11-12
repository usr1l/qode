// Native Connection supplies browser authentication, Host/Origin checks and owner-only access.
import {spawn} from 'node:child_process';

export const inject = ['connection', 'qodeSharedModel'];

export function apply(ctx, config) {
  const models = new Map(config.models.map(model => [model.key, model]));
  const children = new Set();
  ctx.on('webserver/index-inject', table => table.push({
    kind: 'global', name: '__QODE_MODEL_SETTINGS__', value: {models: config.models},
  }));
  function callBridge(input, signal) {
    if (children.size >= 4) throw new Error('Model settings are busy. Try again shortly.');
    return new Promise((resolve, reject) => {
      const child = spawn(config.python, [config.helper, config.path], {
        stdio: ['pipe', 'pipe', 'pipe'],
        env: Object.fromEntries(['PATH', 'HOME', 'LANG'].filter(key => process.env[key] !== undefined)
          .map(key => [key, process.env[key]])),
      });
      children.add(child);
      let output = '', bytes = 0, failed;
      const stop = () => { failed = new Error('Model settings operation interrupted; reopen settings to check the saved value.'); child.kill('SIGTERM'); };
      const timer = setTimeout(stop, 10000);
      signal?.addEventListener('abort', stop, {once: true});
      if (signal?.aborted) stop();
      child.stdout.on('data', chunk => {
        bytes += chunk.length;
        if (bytes > 131072) { failed = new Error('Model settings response too large'); child.kill('SIGTERM'); }
        else output += chunk.toString('utf8');
      });
      child.stderr.resume();
      child.stdin.on('error', () => {});
      child.on('error', error => { failed = error; });
      child.on('close', () => {
        clearTimeout(timer); signal?.removeEventListener('abort', stop); children.delete(child);
        if (failed) return reject(failed);
        try {
          const response = JSON.parse(output);
          if (response.error) throw new Error(response.error);
          resolve(response.result);
        } catch (error) { reject(error); }
      });
      child.stdin.end(JSON.stringify(input));
    });
  }
  ctx.effect(() => ctx.connection.fetch.register({
    path: '/api/qode/model-state', methods: ['GET'], requestBody: 'buffered',
    async fetch() {
      return Response.json(await ctx.qodeSharedModel.refresh(), {headers: {'Cache-Control': 'no-store'}});
    },
  }));
  ctx.effect(() => ctx.connection.fetch.register({
    path: '/api/qode/model-settings', methods: ['POST'], requestBody: 'buffered',
    async fetch(request) {
      try {
        if (!request.headers.get('content-type')?.startsWith('application/json'))
          return Response.json({error: 'Send JSON model settings'}, {status: 415});
        const body = await request.text();
        if (Buffer.byteLength(body) > 65536) return Response.json({error: 'Request too large'}, {status: 413});
        const input = JSON.parse(body);
        const model = models.get(input?.key);
        if (!model) throw new Error('Choose an installed model.');
        const current = await ctx.qodeSharedModel.refresh();
        const available = current.models?.find(item => item.key === model.key)?.reasoning ?? model.reasoning;
        const reasoning = current.model?.key === model.key ? current.model.reasoning : {...available, budget: false};
        return Response.json(await callBridge({...input, reasoning: reasoning ?? {}}, request.signal),
          {headers: {'Cache-Control': 'no-store'}});
      } catch (error) {
        return Response.json({error: String(error.message || error)}, {status: 400, headers: {'Cache-Control': 'no-store'}});
      }
    },
  }));
  ctx.on('dispose', async () => {
    await Promise.all([...children].map(child => new Promise(resolve => {
      child.once('close', resolve); child.kill('SIGTERM');
    })));
  });
}
