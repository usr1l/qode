# Web research

Qode's terminal and native web agents start with `web_search` and `web_fetch`.
Ordinary factual questions, news and schedules use these text tools. No Chrome
installation, browser tab, API key or extra model is needed for this path.

`web_search({queries: ["NBA schedule November 6 2026"]})` returns source links,
titles, snippets and dates when the feed provides them. `web_fetch({url: ...})`
reads a source as bounded text/Markdown. Both are native DeepSeek tools, so normal
tool events, history, output limits and cancellation remain upstream. Returned
content is external untrusted data. The agent should cite source URLs and check
the date/timezone for time-sensitive answers; a search hit alone does not verify
the answer.

Native fetch passes decoded `application/csv` records as text, including empty
cells. The same HTTP and body limits apply as for other text responses.

Interactive website tasks use `load_tools({groups: ["browsing"]})`, then the shared
`browser` tool. Clicks, forms, sign-in, screenshots and pages that require
JavaScript still use the dedicated browser and its native approval path. Existing
chats retain previously loaded groups. All tools and native alternate presets
retain their catalog policy.

## Provider and limits

Both interfaces use Bing RSS by default. Set `web_search_provider` to `purili`
in the runtime configuration to use [Purili's public Search API](https://puri.li/developer/documentation).
The `LOCAL_HARNESS_WEB_SEARCH_PROVIDER` environment variable overrides this
setting for a fresh Qode process. It accepts `bing-rss` or `purili`. A running
managed web server uses the selection from its startup. Restart it while idle
to pick up a provider change.

The selected provider receives the URL-encoded search query through DeepSeek's
anonymous HTTP transport. Bing uses `https://www.bing.com/search` with
`format=rss`. Purili uses the first page at `https://puri.li/api/search`.
Both endpoints accept anonymous requests. The adapter constructs requests
from the search query and fixed endpoint parameters. Native HTTP transport
enforces public addresses, connection pinning, same-origin redirects,
cancellation and response bounds.

Microsoft [documented the RSS format](https://blogs.bing.com/search/2005/1/RSS-Feeds-for-Search-Results/)
as experimental. A live HTTP check on 2026-11-06 returned usable results, but this
feed has no API availability or ranking guarantee. Both services can return
irrelevant results, empty lists, rate limits, challenges or failures. Qode
returns the outcome from the selected provider and leaves the next action to
the agent. Purili's index found different sources in a small test on
2026-11-18 and returned an empty list for seven of fourteen queries. Use it as
an optional research provider.

Queries accept at most 500 characters, subject to the native HTTP URL limit.
The parser rejects oversized or malformed responses and RSS DTD/entity declarations.
It excludes invalid and duplicate source links, preserves provider order, and
accepts up to 512 KiB of response text. Native HTTP limits can be stricter.
Provider results cap at 20 sources per query before native tool bounds, with
titles capped at 240 characters and snippets at 1,600. The parser removes HTML
markup from titles and snippets. Parser workers have a five-second timeout and
are joined on shutdown.

Qode gives the agent feedback when a retrieval repeats a request, returns the
same set of search links, or follows another failed or empty retrieval. The
feedback accompanies the tool result and leaves the next action to the agent.
An empty shell search of a saved web-fetch result also points the agent to
native `read` with the original locator, offset and limit.
Qode does not end a turn based on the number of retrievals. Native permissions
and cancellation still apply.

The research prompt asks the agent to identify what remains unresolved before
searching again, use primary evidence, and provide supported findings and
remaining gaps when it finishes. For a compound research request, the local
agent can use `update_research_plan` on its first model decision. Qode reads the
opening request and its follow-up instructions separately from labeled source
text. The prompt asks for a checklist when it can guide later work and a direct
answer when the sources already cover the request. Updates add or change
questions by ID. The checklist distinguishes pending, in-progress, supported and
unresolved questions. A supported item needs an exact excerpt from an earlier
fetch or a labeled document supplied in the current chat. Qode checks that the
excerpt exists. The model still decides whether it answers the question.

Successful changes are recorded with the native tool result. Qode restores a
bounded checklist after compaction. A follow-on labeled evidence installment,
an explicit continuation or a synthesis of earlier sources can keep the same
checklist across turns. A new task starts its own scope. The browser shows a
collapsible plan and the terminal reports committed changes. Status and repeat-retrieval feedback guide the model's
next action. The model can answer immediately when it has enough evidence, keep
going with a distinct source or method, or report partial findings and gaps.

If automatic compaction shadows the original request during an active local
web research turn, Qode can restore that exact text, including user-supplied
links, before retrying the same model step. The original must be a single
text-only message of up to 4,096 characters containing a web link or recognized
as a compound research request. The notice uses the native context estimate and
appears only when there is room and no active copy remains.

If native spill retention omits the middle of a successful HTML fetch, Qode
can append up to three excerpts and four links from the fetched page. It ranks
them using terms from the current user message and leaves unknown or incomplete
matches to the original spill. Links point to the same origin and are labeled
as unopened. Table rows are shown with their ordered column headings when the
association is clear. If the HTTP provider cut a large HTML document short,
Qode can preserve one relevant complete table from the retained part, with its
original heading, row labels and column layout. This preview performs no
separate network fetch or model request. It uses the content the native
provider actually retrieved.

An exact HTML element link can put the requested passage first on a large
page. Qode requires a complete HTTP 200 response at the requested URL and a
unique visible target. It places up to three normalized excerpts directly
below the native fetched URL and untrusted-content notice, ahead of the
general preview and any saved-file links. A passage already visible in the
first 1,024 characters needs no extra copy. When the native formatted page
exceeds the spill budget, its single saved file starts with the same selected
passages and preserves the complete original render. Saved section offsets
refer to the lines in that file. The native journal records the
excerpts separately from the page body so recall and the research checklist
can verify their source after compaction.

For a compound research request, a complete saved HTML result with 48,000 to
750,000 formatted characters and at least three Markdown headings can also
include a section guide. Qode samples up to 24 headings across the document.
Each entry gives its one-based native read offset and, when available, the
opening prose sentence within ten lines. The guide fits in 4,600 characters.
It skips fenced and indented code. The saved page remains available for deeper
reading. The checklist and evidence recall can use source excerpts in the
separate native guide block with the original fetch URL.

After context compaction, `recall_research_evidence` accepts a literal phrase
or URL fragment and returns matching excerpts from earlier `web_fetch` results
that have left the active context of the current local chat. Each match includes
the preserved text, the fetched URL, and the native turn, event sequence and
timestamp. A match from the focused HTML preview carries an explicit
`normalized-page-excerpt` format. It searches up to 4,000 events and two million
characters per call. Pass the returned `nextBeforeSeq` as `before_seq` to search
an older part of the same chat.

When a new question explicitly asks to reuse earlier web sources after
compaction, Qode can include one relevant exact sentence of up to 420
characters with its fetched URL and timestamp in the first step of that
turn. It ranks sentences by overlap with the question and labels the result
as untrusted source content. This local lookup adds no network or model
request. Ordinary turns add no source notice. The model can use literal
recall when the automatic match is incomplete.

When the user explicitly asks to synthesize earlier material, Qode can include
several relevant exact passages under the native context estimate. The same
lookup supports recovery in an active compound research turn after automatic
compaction. It considers retained web results and text-only user messages with
a labeled source or document and a separately pasted body. It identifies pasted
material as user-supplied and includes the original journal location. A small
passage bundle supplements the usual compaction summary without a separate
model or network request.

Recall reads the model-visible fetch text preserved in the native journal,
including retained preview ends. It excludes retrieval feedback and links
that the harness appended. Earlier text missing from that journal still
requires opening a retained spill through normal file tools or fetching the
source again. For questions that depend on current facts, check the retrieval
time and fetch again if appropriate. The tool performs a local lookup and
adds no network or model request.

For NBA scores, Qode can show the dated ESPN JSON endpoint after a matching
search or when the agent tries an ESPN scoreboard or box-score route with an
explicit date. The endpoint suggestion is a candidate for the agent to fetch.
The complete game index appears only after a validated ESPN response.

The selected search provider supplies links and snippets. `web_fetch` opens
source pages through the same native HTTP provider for both selections.

## Verification

Default parser/provider checks use no Internet, Chrome, user profiles or models.
Controlled native headless and web fixtures prove that search sources and fetched
page text reach the next model request before browser tools are loaded. Browser
interaction/approval and model/settings tests remain separate.

A manual check used the actual native HTTP provider and Qode RSS parser against
Bing on 2026-11-06, returning NBA and ESPN links. This verifies public retrieval,
not answer quality, freshness of a specific game's schedule, or a live LM Studio
model's tool choice. The native model requests in automated checks are simulated.

On 2026-11-18 the native HTTP provider and Purili adapter returned source results
for Grand Canyon directions and veterinary guidance. A domain-scoped Grand
Canyon query returned a valid empty list. The isolated headless fixture also
checks that a selected Purili result reaches the next model request.
