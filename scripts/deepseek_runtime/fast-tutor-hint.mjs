// Request-scoped native composition for one explicit CLI hint. The ordinary
// agent owns the session, the provider request, the transcript and cancellation.
import {createHash} from 'node:crypto';
import {readFile, realpath} from 'node:fs/promises';
import {createRequire} from 'node:module';
import {pathToFileURL} from 'node:url';

export const inject = ['agents', 'tools', 'skills', 'workingDirectory'];
const skillName = 'programming-tutor';
const sectionName = 'qode-fast-tutor-hint';
const hash = input => createHash('sha256').update(input).digest('hex');
const invalid = message => new Error('Fast tutor hint: ' + message);
const markup = /<\/?tool_call(?:\s|>)|<function=|<parameter=|<\|tool_call\|>/i;
const prefixes = ['<tool_call', '</tool_call', '<function=', '<parameter=', '<|tool_call|>'];

// Keep streaming ordinary text. Hold only a suffix which could become native
// tool-call markup once another delta arrives, e.g. '<tool_' followed by 'call>'.
function visiblePrefix(text) {
  if (markup.test(text)) throw invalid('the model returned tool-call markup instead of a hint.');
  const offset = text.lastIndexOf('<');
  return offset >= 0 && prefixes.some(prefix => prefix.startsWith(text.slice(offset).toLowerCase())) ? offset : text.length;
}

export async function apply(ctx, config) {
  const require = createRequire(config.runtimePackage);
  const {renderSkillContent} = await import(pathToFileURL(require.resolve('@deepseek-ai/dsh-skill')));
  let admitted = false;
  let streaming = false;

  ctx.on('system-prompt/assemble', async (_input, context, next) => {
    const assembly = await next();
    const {agent, signal} = context;
    if (!agent || assembly.variables.provider !== 'qode-local')
      throw invalid('a native local model session is required.');
    const cwd = await ctx.workingDirectory.ensure(agent, signal);
    const skill = await ctx.skills.get(skillName, {cwd, scope: agent, signal});
    if (skill?.provider !== 'filesystem' || skill.resourceBase?.kind !== 'directory' ||
        typeof skill.path !== 'string' || await realpath(skill.path) !== config.skillPath ||
        hash(await readFile(config.skillPath, {signal})) !== config.skillHash)
      throw invalid('the trusted programming-tutor skill could not be loaded.');
    const tutor = {name: sectionName, text: renderSkillContent(skill), interpolate: false};
    return {...assembly, contexts: [...assembly.contexts, tutor], tools: []};
  }, {prepend: true});

  ctx.on('agent/pre-step', async (proposal, next) => {
    const decision = await next();
    if (decision.kind === 'reject') return decision;
    const learner = proposal.messages.filter(m => m.source.kind === 'user');
    if (admitted || learner.length !== 1 || learner[0].content.length !== 1 ||
        learner[0].content[0].type !== 'text' || hash(learner[0].content[0].text) !== config.promptHash ||
        !decision.messages.includes(learner[0]))
      throw invalid('expected the original one-shot learner question.');
    const claimed = new Set(proposal.messages.map(m => m.id));
    const catalogs = decision.messages.filter(m => !claimed.has(m.id) && m.source.kind === 'skill-catalog' &&
      m.source.form === 'catalog' && m.source.entries?.some(entry => entry.name === skillName));
    if (catalogs.length !== 1) throw invalid('the native skill catalog could not be identified.');
    const messages = decision.messages.filter(m => m !== catalogs[0]);
    if (messages.some(m => m.source.kind === 'skill-catalog')) throw invalid('unexpected additional skill catalog.');
    admitted = true;
    return {...decision, messages};
  }, {prepend: true});

  ctx.tools.guard(() => 'Fast tutor hints do not execute tools.');
  ctx.on('llm/stream', async function* (options, next) {
    const agent = ctx.agents.get(options.sessionId);
    const header = agent?.session.requestHeader();
    if (!admitted || streaming || !header || (header.tools?.length ?? 0) || (options.tools?.length ?? 0))
      throw invalid('a single tool-free native request is required.');
    streaming = true;
    const tails = new Map();
    for await (const chunk of next()) {
      if (chunk.type === 'tool-call-delta' || chunk.blockType === 'tool-call' ||
          chunk.block?.type === 'tool-call' || (chunk.type === 'finish' && chunk.reason?.kind === 'tool-calls'))
        throw invalid('the model requested a tool instead of a hint.');
      if (chunk.type === 'text-delta') {
        const text = (tails.get(chunk.index) ?? '') + chunk.text;
        const end = visiblePrefix(text);
        tails.set(chunk.index, text.slice(end));
        if (end) yield {...chunk, text: text.slice(0, end)};
        continue;
      }
      if (chunk.type === 'block-end' && chunk.block.type === 'text') {
        if (markup.test(chunk.block.text)) throw invalid('the model returned tool-call markup instead of a hint.');
        const tail = tails.get(chunk.index);
        if (tail) yield {type:'text-delta', index:chunk.index, text:tail};
        tails.delete(chunk.index);
      }
      yield chunk;
    }
  }, {prepend: true});
}
