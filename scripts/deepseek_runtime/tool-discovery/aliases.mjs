// Local metadata only. These terms discover registered tools; they never run one.
export const TOOL_ALIASES = {
  edit: 'replace modify change text',
  write: 'save create file',
  glob: 'locate filename files',
  grep: 'symbol references pattern',
  bash: 'execute command checks',
  web_search: 'lookup news latest current',
  web_fetch: 'retrieve download page contents article',
};

function oneEdit(left, right) {
  if (Math.abs(left.length - right.length) > 1) return false;
  let index = 0;
  while (index < Math.min(left.length, right.length) && left[index] === right[index]) index++;
  if (left.length === right.length) {
    return left.slice(index + 1) === right.slice(index + 1)
      || left[index] === right[index + 1] && left[index + 1] === right[index]
        && left.slice(index + 2) === right.slice(index + 2);
  }
  const [longer, shorter] = left.length > right.length ? [left, right] : [right, left];
  return longer.slice(index + 1) === shorter.slice(index);
}

export function nearbyTool(tools, query) {
  // Correct only one unambiguous name, never words inside a task description.
  if (!/^[a-z_][a-z0-9_]{3,63}$/.test(query)) return undefined;
  const matches = tools.filter(tool => oneEdit(tool.name.toLowerCase(), query));
  return matches.length === 1 ? matches[0] : undefined;
}
