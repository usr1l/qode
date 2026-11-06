// Local, deterministic capability search. The index contains registered metadata,
// never tool implementations, remote content or model-generated definitions.
import {availableGroups, GROUPS, LOADER, SEARCHER} from './catalog.mjs';
import {nearbyTool, TOOL_ALIASES} from './aliases.mjs';

const ignored = new Set(['a', 'an', 'and', 'the', 'to', 'for', 'of', 'in', 'on', 'with', 'my', 'me',
  'i', 'need', 'want', 'use', 'using', 'tool', 'tools', 'please', 'can', 'how']);
const words = text => [...new Set(text.toLowerCase().match(/[\p{L}\p{N}_]+/gu) ?? [])]
  .filter(word => !ignored.has(word));
const stem = word => word.length > 4 ? word.replace(/(?:ing|s)$/, '') : word;
const terms = text => new Set(words(text).map(stem));

export function searchCatalog(tools, query, available = availableGroups(tools)) {
  if (typeof query !== 'string' || !query.trim() || query.length > 256)
    throw new Error('Use a non-empty capability query of at most 256 characters.');
  const normalized = query.trim().toLowerCase();
  const tokens = words(normalized).map(stem);
  const exact = tools.find(tool => tool.name.toLowerCase() === normalized);
  if (exact && ![LOADER, SEARCHER].includes(exact.name)) {
    const group = available.find(name => GROUPS[name].tools.includes(exact.name));
    return {groups: group ? [group] : [], matches: [{name: exact.name, description: exact.description?.slice(0, 180) ?? ''}]};
  }
  if (!tokens.length) return {groups: [], matches: []};
  const scoreOf = (labels, descriptions) => tokens.reduce((sum, token) =>
    sum + (labels.has(token) ? 4 : descriptions.has(token) ? 1 : 0), 0);
  const grouped = new Set(available.flatMap(name => GROUPS[name].tools));
  const named = new Set(words(normalized));
  const nameBonus = members => members.some(tool => named.has(tool.name.toLowerCase())) ? 4 : 0;
  const visible = tools.filter(tool => !grouped.has(tool.name) && ![LOADER, SEARCHER].includes(tool.name)).map(tool => ({
    members: [tool], score: scoreOf(terms(tool.name + ' ' + tool.name.replaceAll('_', ' ') + ' ' + (TOOL_ALIASES[tool.name] ?? '')),
      terms(tool.description ?? '')) + nameBonus([tool]),
  }));
  const ranked = [...visible, ...available.map(name => {
    const group = GROUPS[name];
    const members = tools.filter(tool => group.tools.includes(tool.name));
    const labels = terms([name, group.description, group.keywords,
      ...members.map(tool => tool.name + ' ' + tool.name.replaceAll('_', ' ') + ' ' + (TOOL_ALIASES[tool.name] ?? ''))].join(' '));
    const descriptions = terms(members.map(tool => tool.description ?? '').join(' '));
    const required = group.requiredKeywords && terms(group.requiredKeywords);
    const score = required && !tokens.some(token => required.has(token)) ? 0 : scoreOf(labels, descriptions) + nameBonus(members);
    return {name, members: members.length ? members : [{name, description: group.description, kind: 'instructions'}], score};
  })].filter(match => match.score >= 4).sort((a, b) => b.score - a.score);
  if (!ranked.length) {
    const nearby = nearbyTool(tools.filter(tool => ![LOADER, SEARCHER].includes(tool.name)), normalized);
    if (nearby) return searchCatalog(tools, nearby.name, available);
  }
  // A broad query must not eagerly load the entire catalog. The caller can
  // refine it or explicitly load named groups through the compatibility loader.
  const groups = ranked.filter(match => match.score >= ranked[0].score * .6).slice(0, 2);
  return {groups: groups.flatMap(match => match.name ? [match.name] : []), matches: groups.flatMap(match => match.members.map(tool => ({
    name: tool.name, description: tool.description?.slice(0, 180) ?? '',
    ...(tool.kind ? {kind: tool.kind} : {}), ...(match.name ? {group: match.name} : {already_available: true}),
  })))};
}
