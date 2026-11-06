// Match the pinned native loader conservatively; leave custom skill tools intact.
export const NATIVE_SKILL_DESCRIPTION = 'Load the full instructions for a skill. Call it before acting on a task that names or clearly matches a skill in the session skill catalog.';
const SKILL_DESCRIPTION = 'Load instructions for an exact name in the available skill catalog. Find executable tools with search_tools.';

export async function selectSkillCatalog(ctx, assembly, context) {
  const skill = assembly.tools.find(tool => tool.name === 'skill');
  if (skill?.description !== NATIVE_SKILL_DESCRIPTION) return assembly;
  const skills = ctx.get('skills'), workingDirectory = ctx.get('workingDirectory');
  if (!skills || !workingDirectory) return assembly;
  // Reuse native scoped discovery and its cache. Never infer an empty catalog
  // from a failed/incomplete provider or remove a user-invoked skill's messages.
  const snapshot = await skills.snapshot({scope: context.agent,
    cwd: await workingDirectory.ensure(context.agent, context.signal), signal: context.signal});
  context.signal.throwIfAborted();
  if (!snapshot.complete) return assembly;
  const available = snapshot.skills.some(skill => skill.invocation.modelInvocable);
  return {...assembly, tools: assembly.tools.flatMap(tool => tool !== skill ? [tool]
    : available ? [{...tool, description: SKILL_DESCRIPTION}] : [])};
}
