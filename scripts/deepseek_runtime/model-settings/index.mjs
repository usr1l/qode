// Native Connection supplies browser authentication, Host/Origin checks and owner-only access.
import {spawn} from 'node:child_process';

export const inject = ['connection', 'qodeSharedModel', 'agents', 'sessions'];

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
    path: '/api/qode/tools', methods: ['POST'], requestBody: 'buffered',
    async fetch(request) {
      const response = (body, status = 200) => Response.json(body, {
        status, headers: {'Cache-Control': 'no-store'}});
      try {
        if (!request.headers.get('content-type')?.startsWith('application/json'))
          return response({error: 'Send JSON tool settings.'}, 415);
        const body = await request.text();
        if (Buffer.byteLength(body) > 4096) return response({error: 'Request too large.'}, 413);
        const input = JSON.parse(body);
        if (!input || typeof input !== 'object' || Array.isArray(input)
            || Object.keys(input).some(key => !['action', 'session_id'].includes(key))
            || !['read', 'reset'].includes(input.action)
            || typeof input.session_id !== 'string' || !/^[A-Za-z0-9_-]{1,250}$/.test(input.session_id))
          return response({error: 'Choose a conversation and a read or reset action.'}, 400);
        const agent = ctx.agents.get(input.session_id);
        if (!agent || agent.session.header.origin === 'subagent' || agent.session.header.parentSession !== undefined)
          return response({error: 'Open an ordinary conversation to inspect its tool access.'}, 409);
        const service = ctx.get('qodeToolDiscovery');
        if (!service) return response({error: 'Tool inspection is unavailable in this composition.'}, 409);
        if (input.action === 'reset') {
          await service.reset(agent, request.signal);
          if (!await ctx.sessions.flush(agent.session))
            throw new Error('Tool reset durability is unconfirmed. Inspect state before retrying.');
        }
        return response(await service.snapshot(agent, request.signal));
      } catch (error) { return response({error: String(error.message || error).slice(0, 2000)}, 400); }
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
