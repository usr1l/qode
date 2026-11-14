// Project only native winning summaries. Discovery never loads skill bodies.
export const MAX_SKILLS = 128;
const text = (value, maximum) => typeof value === 'string' ? value.slice(0, maximum) : undefined;

export function listObservation(catalog, {limit = MAX_SKILLS, warnings = []} = {}) {
  if (!Number.isInteger(limit) || limit < 1 || limit > MAX_SKILLS)
    throw new Error('Choose a skill list limit from 1 through 128.');
  if (!catalog || !Array.isArray(catalog.skills) || typeof catalog.complete !== 'boolean')
    throw new Error('Native skill discovery returned an invalid snapshot.');
  const skills = [];
  let size = 0;
  for (const entry of catalog.skills.slice(0, limit)) {
    if (typeof entry.name !== 'string' || entry.name.length > 256
        || !/^[a-z0-9]+(?:-[a-z0-9]+)*$/.test(entry.name))
      throw new Error('Native skill discovery returned an invalid name.');
    const summary = {name: entry.name, description: text(entry.description, 1000) ?? '',
      source: text(entry.source, 256) ?? 'unknown', provider: text(entry.provider, 256) ?? 'unknown'};
    if (typeof entry.path === 'string') summary.path = text(entry.path, 4096);
    if (entry.invocation && ['userInvocable', 'modelInvocable'].every(key => typeof entry.invocation[key] === 'boolean'))
      summary.invocation = {userInvocable: entry.invocation.userInvocable, modelInvocable: entry.invocation.modelInvocable};
    size += Buffer.byteLength(JSON.stringify(summary));
    if (size > 256 * 1024) break;
    skills.push(summary);
  }
  return {skills, complete: catalog.complete, discovered_count: catalog.skills.length,
    truncated: skills.length < catalog.skills.length,
    warnings: warnings.slice(0, 20).map(value => String(value).slice(0, 1000))};
}
