// Exact 0.2.1-rc.5 sections from dsh-harness-dev-context. Unfamiliar and
// value-bearing legacy paragraphs stay intact, including their native history.
export const HARNESS_SOURCE = 'The runtime context names the DeepSeek Harness implementation checkout. The checkout location and current working directory are separate values and may differ; never infer the working directory from the checkout path. Use pwd to determine the current working directory. Use this checkout only to inspect or extend DSH itself.';
export const WEB_SURFACE = 'You are interacting with the user through the DeepSeek Harness Web GUI whose URL the runtime context names. When the user refers to "this page", "this GUI", or "this app" without naming another target, they mean this GUI. The browser provides no implicit DOM, route, or screenshot context. The client-plugin HMR receiver is active, but client-plugin changes reload without a refresh only while `pnpm run dev:web` is also running from this same checkout to rebuild their bundles; verify that watcher before promising automatic updates. Every other change \u2014 the apps/web shell and plain packages \u2014 requires rebuilding the affected Web artifacts and verifying this existing URL after a page refresh. Starting another server does not update this GUI. The apps/web Vite entry builds the shell but is not a standalone application because only dsh web injects window.__DSH_BOOT__. Do not start a replacement server unless the user asks; if one is needed, use a managed background job and verify its exact URL.';
const SOURCE_SUMMARY = 'The runtime context names the DSH implementation checkout, which may differ from the working directory. Use pwd to determine the working directory. Use the checkout only for DSH work.';
const WEB_SUMMARY = 'You are using the DeepSeek Harness Web GUI named in runtime context. "This page", "this GUI" and "this app" refer to it unless another target is named. No implicit DOM, route or screenshot context is provided. Do not start a replacement server unless the user asks. Before inspecting or changing DSH itself, load_tools({groups:["harness_development"]}).';

export function hasHarnessDevelopment(sections) {
  return sections.some(section => section.name === 'harness:source' && section.text === HARNESS_SOURCE)
    && sections.some(section => section.name === 'app:web-surface' && section.text === WEB_SURFACE);
}

export function selectHarnessDevelopment(sections, groups) {
  if (groups.includes('harness_development') || !hasHarnessDevelopment(sections)) return sections;
  return sections.map(section => section.name === 'harness:source' ? {...section, text: SOURCE_SUMMARY}
    : section.name === 'app:web-surface' ? {...section, text: WEB_SUMMARY} : section);
}
