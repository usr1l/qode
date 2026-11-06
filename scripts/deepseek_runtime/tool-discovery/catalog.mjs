// Defer known capability bundles. Custom tools and required policies remain visible.
import {hasHarnessDevelopment, selectHarnessDevelopment} from './harness-development.mjs';
export const GROUPS = {
  coding: {description: 'Edit and search files, run commands, manage background jobs.',
    keywords: 'code coding program programming shell terminal bash tests testing repository directory filesystem patch process output kill',
    tools: ['bash', 'edit', 'write', 'glob', 'grep', 'working_directory', 'job_list', 'job_output', 'job_kill'],
    sections: ['tool:bash', 'tool:edit', 'tool:write', 'tool:glob', 'tool:grep', 'tool:jobs']},
  files: {description: 'Edit, write and search local files.',
    keywords: 'code coding program programming repository filesystem patch find text symbol',
    tools: ['edit', 'write', 'glob', 'grep'], sections: ['tool:edit', 'tool:write', 'tool:glob', 'tool:grep']},
  shell: {description: 'Run commands and tests, change directory, manage background jobs.',
    keywords: 'shell terminal bash tests testing execute process output kill',
    tools: ['bash', 'working_directory', 'job_list', 'job_output', 'job_kill'], sections: ['tool:bash', 'tool:jobs']},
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
  harness_development: {description: 'Instructions for inspecting or extending the DeepSeek Harness Web GUI itself.',
    keywords: 'harness dsh gui hmr vite rebuild watcher',
    requiredKeywords: 'harness dsh gui hmr vite harness_development', tools: [], sections: []},
};
export const GROUP_NAMES = Object.keys(GROUPS);
export const LOADER = 'load_tools';
export const SEARCHER = 'search_tools';
// Exact tool-specific paragraph from pinned dsh-client-ui-deliverables
// 0.2.1-rc.5. Keep general file-link guidance; unfamiliar versions stay intact.
export const PRESENT_GUIDANCE = 'Do not call present just to list edited source files, or run commands to check whether a diff view will appear. '
  + 'Use present when a separate file card helps the user open the complete deliverable, including images, Office documents, spreadsheets, and slide decks. '
  + 'Each presented file adds a card below the reply, with preview and native-open actions. '
  + 'Avoid repeating results already shown inline unless the separate card adds useful access. ';
const optional = new Set(Object.values(GROUPS).flatMap(group => group.tools));

export function availableGroups(tools, sections = [], loading = 'lazy') {
  const names = new Set(tools.map(tool => tool.name));
  return GROUP_NAMES.filter(name => loading === 'compact' ? name !== 'coding' : !['files', 'shell'].includes(name))
    .filter(name => GROUPS[name].tools.some(tool => names.has(tool))
    || name === 'harness_development' && hasHarnessDevelopment(sections));
}

export function selectCatalog(assembly, groups) {
  const enabled = new Set(groups);
  const activeTools = new Set([...enabled].flatMap(name => GROUPS[name]?.tools ?? []));
  const activeSections = new Set([...enabled].flatMap(name => GROUPS[name]?.sections ?? []));
  const hiddenSections = new Set(GROUP_NAMES.flatMap(name => GROUPS[name].sections)
    .filter(name => !activeSections.has(name)));
  return {...assembly,
    tools: assembly.tools.filter(tool => !optional.has(tool.name) || activeTools.has(tool.name)),
    sections: selectHarnessDevelopment(assembly.sections, groups).filter(section => !hiddenSections.has(section.name)).map(section =>
      !enabled.has('presentation') && section.name === 'ui:deliverable-file-references' && typeof section.text === 'string'
        ? {...section, text: section.text.replace(PRESENT_GUIDANCE, '')} : section),
  };
}

export function discoveryText(tools, groups, sections = [], loading = 'lazy') {
  const active = new Set(groups);
  const activeTools = new Set(groups.flatMap(name => GROUPS[name]?.tools ?? []));
  return 'Use search_tools with a task description or exact tool name to find and load capabilities. '
    + 'For edits, discover missing edit/write tools with search_tools (query: "edit files"). '
    + 'For commands, discover missing bash with search_tools (query: "bash"). '
    + 'Matching tools and their instructions become available in the next request; wait before calling them. '
    + 'Loading grants no permissions. load_tools also accepts group names: '
    + availableGroups(tools, sections, loading).map(name => name + (active.has(name)
      || GROUPS[name].tools.length && GROUPS[name].tools.every(tool => activeTools.has(tool)) ? ' (loaded)' : '')).join(', ') + '.';
}
