// Reuse native request-header order; definitions and admission always come from
// the current assembly. This adds no history store or persistent registration.
export function stableToolOrder(tools, previous = []) {
  if (!previous.length) return tools;
  const current = new Map(tools.map(tool => [tool.name, tool]));
  const ordered = [];
  for (const tool of previous) {
    const admitted = current.get(tool.name);
    if (admitted) { ordered.push(admitted); current.delete(tool.name); }
  }
  return [...ordered, ...tools.filter(tool => current.has(tool.name))];
}
