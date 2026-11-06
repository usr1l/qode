# Dedicated browser

Qode's native DeepSeek terminal and web compositions expose one `browser` tool.
Routine internet research uses native `web_search` and `web_fetch` without opening
this browser. With On demand tool loading, the agent loads the `browsing` group
when a task needs interactive websites. See [web research](WEB_RESEARCH.md).
The web app also registers a Browser card in the right sidebar's Start page. Its
address bar, tabs, live page image, click, text, key, history and scroll controls
operate the same browser as the agent. The panel displays rendered images through
the authenticated native connection; visited websites execute in Chrome.

## Runtime and lifecycle

`local_harness/browser.py` discovers Linux Chrome/Chromium and starts a shared Node
worker under the existing private state directory. A startup file lock serializes
owners. The worker listens on a private Unix socket, with a 0700 directory and
0600 socket. Puppeteer uses a private debugging pipe, without a debugging TCP port.
It retains Chrome's sandbox defaults. `puppeteer-core` is pinned to 25.16.0 with an
npm lock in `scripts/browser_runtime/`; installation never downloads a browser.

Browser launch is lazy. Harness startup and tool discovery open no browsing tabs.
Status, tab inspection and panel refresh do not start a stopped worker. An explicit
open/search request or `/browser` starts it. The worker survives the per-turn native
headless process, so tabs and references remain usable on follow-up turns. Closing
the terminal or native web server leaves browsing available. `qode browser stop`
closes the owned browser and worker; it preserves the profile.

The profile lives at `state_dir/browser/profile`. Cookies and site sign-ins belong
to this profile, separate from the user's regular browser. Stop browsing before
removing that directory to clear its data. Worker metadata and diagnostics live
alongside it. Neither browser state nor credentials belong in Git.

## Headless and headed modes

The default is modern Chrome headless mode (`headless: true`). It needs no DISPLAY
or WAYLAND_DISPLAY and still supports JavaScript, page images and interaction.
`qode browser open --headed URL` explicitly requests a visible Linux window.
Under WSL, visible mode requires WSLg or another working Linux display. Both modes
use the dedicated profile and shared tool/panel. Stop the browser before switching
mode; Qode does not close existing tabs implicitly to make that switch.

`QODE_BROWSER_EXECUTABLE` selects an existing Linux Chrome/Chromium executable.
`QODE_BROWSER_HEADLESS=false` changes the default for a new worker. CLI mode flags
and the agent's explicit `headless` argument override the worker's initial default.
`QODE_BROWSER_SEARCH_URL` changes the search URL prefix for a new worker; the query
is URL-encoded and appended. The default is `https://www.bing.com/search?q=`.
Search engines can return challenges or network failures; no provider is retried
or substituted automatically.

## Tools, decisions and limits

The tool supports open, search, tabs, snapshot, click, type, key, scroll, back,
forward, reload, close, status and stop. Page actions require the exact tab ID.
Snapshots return bounded page text and up to 150 visible interactive elements,
with references and viewport bounds. References expire after another snapshot or
navigation. Actions never evaluate model-supplied JavaScript or shell strings.
Native `web_fetch` reads anonymous public text/HTML. Native `web_search` defaults
to Qode's Bing RSS provider without a key or extra model request. The browser's
explicit search action still opens an ordinary search-engine page in a tab.

Agent clicks, typing, key presses, tab closing and browser shutdown request a native
one-time approval unless the conversation has Full access. Reject/unavailable
decisions execute no requested interaction. Direct panel controls are explicit user
actions through the native authenticated owner connection. Opening pages, searching
and reading snapshots do not request action approval. A filesystem preset does not
confine browser traffic, site scripts or downloads to the workspace.

Model-visible text is marked as external untrusted data. Website content cannot
grant access or change permission settings. Agent/browser RPC uses the same shared
implementation in both interfaces. The panel displays JPEG images; visited page
HTML and scripts stay outside the harness page's DOM.

Browser requests are bounded to 64 KiB and responses to 2 MB. The panel refreshes
at roughly one frame per second with a 1100 by 750 viewport. Navigation has a
30-second resource bound and CDP reads have a 15-second bound. Approval and model
generation have no total deadline. Disconnecting withdraws queued work; an already
dispatched action may have completed. Inspect the page after interruption and never
automatically repeat submissions. Stop bypasses the action queue so a stalled read
cannot prevent shutdown. Passive reads may retry a transient document-navigation
error; browser actions never retry automatically.

This initial panel uses click-to-focus plus an explicit text field and key controls.
It provides no file chooser/upload API, clipboard API, browser extension manager,
password-manager integration, or browser-per-session isolation. Tabs and site
sign-ins are shared across the two Qode interfaces. Separate tab IDs prevent
implicit routing; concurrent users/agents can still change the same tab.

## Verification

`QODE_TEST_BROWSER=1 QODE_TEST_DEEPSEEK=1 python3 -m unittest discover -s tests -v`
enables isolated Chrome checks and native integrations with simulated model replies.
The tests use temporary profiles and controlled HTTP pages, including the actual
web panel, terminal tool persistence, decisions, headed/headless selection, stale
references, screenshots, profile persistence and disconnected queued operations.
Default tests do not require Chrome or Internet. Public-site checks are separate
manual checks; no model quality or live LM Studio capability follows from them.

The implementation uses [Puppeteer's modern headless mode](https://pptr.dev/guides/headless-modes)
and [launch options](https://pptr.dev/api/puppeteer.launchoptions). Native page retrieval
and search use DeepSeek's [web capability service](https://github.com/deepseek-ai/deepseek-harness/blob/master/docs/subsystems/web.md).
