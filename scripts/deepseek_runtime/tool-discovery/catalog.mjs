// Defer known capability bundles. Custom tools and required policies remain visible.
export const GROUPS = {
  coding: {description: 'Edit and search files, run commands, manage background jobs.',
    keywords: 'code coding program programming shell terminal bash tests testing repository directory filesystem patch process output kill',
    tools: ['bash', 'edit', 'write', 'glob', 'grep', 'working_directory', 'job_list', 'job_output', 'job_kill'],
    sections: ['tool:bash', 'tool:edit', 'tool:write', 'tool:glob', 'tool:grep', 'tool:jobs']},
  planning: {description: 'Track task plans and todo lists; exit plan mode.', keywords: 'plan checklist tasks steps',
    tools: ['todo_write', 'exit_plan_mode'], sections: []},
  questions: {description: 'Ask the user structured questions and choices.', keywords: 'question questionnaire clarify clarification options',
    tools: ['ask_user_question'], sections: []},
  presentation: {description: 'Present existing files as downloadable deliverables.', keywords: 'present deliver delivery download document spreadsheet slides',
    tools: ['present'], sections: []},
  images: {description: 'Read local images and screenshots.', keywords: 'image picture photo visual inspect png jpeg',
    tools: ['read_image'], sections: []},
  browsing: {description: 'Interact with websites using clicks, forms, sign-in and screenshots. Ordinary research uses web_search and web_fetch without this group.',
    keywords: 'browser browsing website click form login screenshot navigate', tools: ['browser'], sections: ['qode-browser']},
  goals: {description: 'Create, inspect and update persistent task goals.',
    keywords: 'goal objective persistent', tools: ['create_goal', 'get_goal', 'update_goal'], sections: ['tool:goal']},
  delegation: {description: 'Delegate work to agents, control agents and run workflows.',
    keywords: 'delegate delegation agent parallel workflow', tools: ['subagent', 'subagent_fork', 'list_agents', 'send_message', 'interrupt_agent', 'workflow'],
    sections: ['tool:subagent', 'tool:subagent_fork', 'tool:workflow']},
  scheduling: {description: 'Create, inspect, change and delete scheduled tasks.',
    keywords: 'schedule scheduling scheduled reminder timer recurring', tools: ['schedule_create', 'schedule_list', 'schedule_update', 'schedule_delete'], sections: []},
};
export const GROUP_NAMES = Object.keys(GROUPS);
export const LOADER = 'load_tools';
export const SEARCHER = 'search_tools';
// Auto is a stable everyday policy, not a task classifier or another model.
// Job management remains discoverable; legacy Coding still loads its full group.
export const AUTO_TOOLS = ['read', 'skill', 'web_search', 'web_fetch', 'bash', 'edit', 'write', 'glob', 'grep', 'working_directory'];
export const AUTO_SECTIONS = ['tool:bash', 'tool:edit', 'tool:write', 'tool:glob', 'tool:grep'];

export function resolveToolPolicy(preferences = {}) {
  const catalog = preferences.tool_catalog ?? 'general';
  const loading = preferences.tool_loading ?? 'lazy';
  if (!['auto', 'general', 'coding'].includes(catalog) || !['lazy', 'eager'].includes(loading))
    throw new Error('Unknown saved tool policy. Reopen Chat settings.');
  return {policy: loading === 'eager' ? 'all' : catalog, catalog, loading,
    label: loading === 'eager' ? 'All tools' : {auto: 'Auto', general: 'General (legacy)', coding: 'Coding (legacy)'}[catalog],
    default_groups: catalog === 'coding' ? ['coding'] : [],
    core_tools: catalog === 'auto' ? [...AUTO_TOOLS] : [],
    core_sections: catalog === 'auto' ? [...AUTO_SECTIONS] : []};
}
// Exact tool-specific paragraph from pinned dsh-client-ui-deliverables
// 0.2.1-rc.5. Keep general file-link guidance; unfamiliar versions stay intact.
export const PRESENT_GUIDANCE = 'Do not call present just to list edited source files, or run commands to check whether a diff view will appear. '
  + 'Use present when a separate file card helps the user open the complete deliverable, including images, Office documents, spreadsheets, and slide decks. '
  + 'Each presented file adds a card below the reply, with preview and native-open actions. '
  + 'Avoid repeating results already shown inline unless the separate card adds useful access. ';
const optional = new Set(Object.values(GROUPS).flatMap(group => group.tools));

export function availableGroups(tools) {
  const names = new Set(tools.map(tool => tool.name));
  return GROUP_NAMES.filter(name => GROUPS[name].tools.some(tool => names.has(tool)));
}

export function selectCatalog(assembly, groups, {core_tools = [], core_sections = []} = {}) {
  const enabled = new Set(groups);
  const activeTools = new Set([...core_tools, ...[...enabled].flatMap(name => GROUPS[name]?.tools ?? [])]);
  const hiddenSections = new Set(GROUP_NAMES.filter(name => !enabled.has(name))
    .flatMap(name => GROUPS[name].sections).filter(name => !core_sections.includes(name)));
  return {...assembly,
    tools: assembly.tools.filter(tool => !optional.has(tool.name) || activeTools.has(tool.name)),
    sections: assembly.sections.filter(section => !hiddenSections.has(section.name)).map(section =>
      !enabled.has('presentation') && section.name === 'ui:deliverable-file-references' && typeof section.text === 'string'
        ? {...section, text: section.text.replace(PRESENT_GUIDANCE, '')} : section),
  };
}

export function discoveryText(tools, groups, policy = resolveToolPolicy()) {
  const active = new Set(groups);
  return 'Tool policy: ' + policy.label + '. '
    + (policy.policy === 'auto' ? 'Everyday file, text research, editing and command tools are already available. ' : '')
    + 'Use search_tools with a task description or exact tool name to find and load optional capabilities. '
    + 'Matching tools and their instructions become available in the next request; wait before calling them. '
    + 'Loading grants no permissions. load_tools also accepts group names: '
    + availableGroups(tools).map(name => name + (active.has(name) ? ' (loaded)' : '')).join(', ') + '.';
}
