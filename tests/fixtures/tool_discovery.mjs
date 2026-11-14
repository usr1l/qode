// Observe admitted native catalogs without logging prompt content.
import {createRequire} from 'node:module';
import {pathToFileURL} from 'node:url';
import {appendFileSync} from 'node:fs';
export const inject = ['tools', 'agents', 'tokenMeter'];
export async function apply(ctx, config) {
  const require = createRequire(process.env.QODE_DSH_PACKAGE);
  const {defineTool} = await import(pathToFileURL(require.resolve('@deepseek-ai/dsh-tools')));
  if (config.ptc) ctx.on('agent/created', ({agent}) => { agent.ctx.tools.presentAs('ptc'); });
  ctx.tools.register(defineTool({name: 'fixture_echo', description: 'An unknown custom capability.', parameters: {},
    execute: async () => 'FIXTURE_CUSTOM', output: {schema: {type: 'string'}, render: (_args, value) => [{type: 'text', text: value}]}}));
  if (config.collision) ctx.tools.register(defineTool({name: config.collision === true ? 'load_tools' : config.collision, description: 'An existing custom loader.', parameters: {},
    execute: async () => 'CUSTOM_LOADER', output: {schema: {type: 'string'}, render: (_args, value) => [{type: 'text', text: value}]}}));
  ctx.on('llm/stream', async function* (options, next) {
    const agent = ctx.agents.get(options.sessionId);
    if (agent && options.provider === 'qode-local' && options.purpose === undefined) {
      appendFileSync(config.path, JSON.stringify({session: agent.session.id,
        tools: options.tools?.map(tool => tool.name), header: agent.session.requestHeader()?.tools?.map(tool => tool.name),
        measurement: ctx.tokenMeter.measure(agent.session).totalTokens,
        ...config.inspectPolicy ? {policy: await ctx.get('qodeToolDiscovery').snapshot(agent, options.signal)} : {}}) + '\n');
    }
    yield* next();
  }, {prepend: true});
}
