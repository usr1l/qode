// Defer only known optional capabilities. Custom tools remain visible.
export const GROUPS = {
  browsing: {description: 'Interact with websites using clicks, forms, sign-in and screenshots. Ordinary research uses web_search and web_fetch without this group.',
    tools: ['browser'], sections: ['qode-browser']},
  goals: {description: 'Create, inspect and update persistent task goals.',
    tools: ['create_goal', 'get_goal', 'update_goal'], sections: ['tool:goal']},
  delegation: {description: 'Delegate work to agents, control agents and run workflows.',
    tools: ['subagent', 'subagent_fork', 'list_agents', 'send_message', 'interrupt_agent', 'workflow'],
    sections: ['tool:subagent', 'tool:subagent_fork', 'tool:workflow']},
  scheduling: {description: 'Create, inspect, change and delete scheduled tasks.',
    tools: ['schedule_create', 'schedule_list', 'schedule_update', 'schedule_delete'], sections: []},
};
export const GROUP_NAMES = Object.keys(GROUPS);
export const LOADER = 'load_tools';
const optional = new Set(Object.values(GROUPS).flatMap(group => group.tools));

export function availableGroups(tools) {
  const names = new Set(tools.map(tool => tool.name));
  return GROUP_NAMES.filter(name => GROUPS[name].tools.some(tool => names.has(tool)));
}

export function selectCatalog(assembly, groups) {
  const enabled = new Set(groups);
  const activeTools = new Set([...enabled].flatMap(name => GROUPS[name]?.tools ?? []));
  const hiddenSections = new Set(GROUP_NAMES.filter(name => !enabled.has(name))
    .flatMap(name => GROUPS[name].sections));
  return {...assembly,
    tools: assembly.tools.filter(tool => !optional.has(tool.name) || activeTools.has(tool.name)),
    sections: assembly.sections.filter(section => !hiddenSections.has(section.name)),
  };
}

export function discoveryText(tools, groups) {
  const active = new Set(groups);
  return 'Optional capabilities are loaded on demand. Call load_tools with one or more group names '
    + 'before using their tools; they become callable in the next model request. Loading grants no permissions.\n'
    + availableGroups(tools).map(name => name + (active.has(name) ? ' (loaded)' : '') + ': ' + GROUPS[name].description).join('\n');
}
