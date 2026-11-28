// Offer history reads when a currently eligible original can be recovered.
import {activeObservations} from '../thread-settings/checkpoint-observations.mjs';
import {visibleBoundary} from '../thread-settings/checkpoint-boundaries.mjs';
import {hasCheckpoint, readCheckpointSources} from '../thread-settings/checkpoint-retrieval.mjs';
import {usesDistillCheckpoints} from '../thread-settings/lifecycle.mjs';

const name = 'checkpoint_read';
export const checkpointReadSchema = {name,
  description: 'Read original evidence by literal query or msg:N. To recall why an approach ended or a decision changed, use boundary with a topic phrase, or * to list recent boundaries. Continue using next_offset.',
  parameters: {
    boundary: {type: 'string', description: 'Topic phrase for task boundaries, or * for all. Newest first.'},
    query: {type: 'string', description: 'Literal wording or filename in compacted public messages. Oldest matches first.'},
    ref: {type: 'string', description: 'Exact source reference, such as msg:17.'},
    offset: {type: 'integer', description: 'UTF-16 character offset for ref. For query or boundary, the number of matching results already read.'},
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
    // DSH assembles tools before appending the pending user message. Exact
    // lookup at execution time still requires a genuinely aged observation.
    if (!supported || (!hasCheckpoint(agent.session) && !visibleBoundary(agent.session) && !activeObservations(agent.session, true).size)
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
