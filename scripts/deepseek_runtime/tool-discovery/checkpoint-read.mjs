// Offer history reads only after this agent has compacted its own conversation.
import {hasCheckpoint, readCheckpointSources} from '../thread-settings/checkpoint-retrieval.mjs';
import {usesDistillCheckpoints} from '../thread-settings/lifecycle.mjs';

const name = 'checkpoint_read';
export const checkpointReadSchema = {name,
  description: 'Read original evidence from this conversation. Supply a literal query or a msg:N reference. For long messages use the returned next_offset.',
  parameters: {
    query: {type: 'string', description: 'Literal text to find in earlier public messages.'},
    ref: {type: 'string', description: 'Exact source reference, such as msg:17.'},
    offset: {type: 'integer', description: 'Character offset for continuing an exact source read.'},
  }
};

export function checkpointReadCatalog(ctx, defineTool) {
  const registrations = new WeakMap();
  const definition = defineTool({...checkpointReadSchema,
    output: {schema: {type: 'string'}, render: (_args, value) => [{type: 'text', text: value}]},
    isConcurrencySafe: () => true,
    async execute(args, exec) {
      exec.signal.throwIfAborted();
      const agent = exec.agent, header = agent?.session.requestHeader();
      if (!registrations.has(agent) || exec.parent !== undefined || header?.config.provider !== 'qode-local'
          || !header.tools?.some(tool => tool.name === name))
        throw new Error('Checkpoint history is unavailable for this request.');
      const {model} = await ctx.qodeSharedModel.refresh();
      exec.signal.throwIfAborted();
      if (!usesDistillCheckpoints(model) || model.id !== header.config.model)
        throw new Error('The loaded checkpoint model changed.');
      return readCheckpointSources(agent.session, args);
    }});

  return async (assembly, agent, supported) => {
    const dispose = registrations.get(agent);
    if (!supported || !hasCheckpoint(agent.session)
        || !usesDistillCheckpoints((await ctx.qodeSharedModel.refresh()).model)) {
      if (!dispose) return assembly;
      dispose();
      registrations.delete(agent);
      return {...assembly, tools: assembly.tools.filter(tool => tool.name !== name)};
    }
    if (dispose || assembly.tools.some(tool => tool.name === name) || ctx.tools.get(name, agent)) return assembly;
    registrations.set(agent, agent.ctx.tools.register(definition));
    const schema = ctx.tools.schemas(agent).find(tool => tool.name === name);
    return {...assembly, tools: [...assembly.tools, schema]};
  };
}
