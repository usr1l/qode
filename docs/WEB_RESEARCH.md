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

Interactive website tasks use `load_tools({groups: ["browsing"]})`, then the shared
`browser` tool. Clicks, forms, sign-in, screenshots and pages that require
JavaScript still use the dedicated browser and its native approval path. Existing
chats retain previously loaded groups. All tools and native alternate presets
retain their catalog policy.

## Provider and limits

The shared launch overlay selects `qode-bing-rss` for native web search and `http`
for page retrieval. Search sends the query to
`https://www.bing.com/search?format=rss&q=...` through DeepSeek's anonymous HTTP
fetch provider. The query is URL-encoded data; it cannot change the destination.
The original prompt, chat history, model credentials and browser cookies are not
sent to the search engine. Native HTTP transport enforces public addresses,
connection pinning, same-origin redirects, cancellation and response bounds.

Microsoft [documented the RSS format](https://blogs.bing.com/search/2005/1/RSS-Feeds-for-Search-Results/)
as experimental. A live HTTP check on 2026-11-06 returned usable results, but this
feed has no API availability or ranking guarantee. It can return poor results,
rate limits, challenges or failures. Qode reports those outcomes without an
automatic browser, hosted-model or alternate-provider fallback. An empty valid
feed remains empty; no sources are invented.

Queries accept at most 500 characters, subject to the native HTTP URL limit.
The parser rejects oversized/malformed feeds, DTD/entity declarations and invalid
source links. It accepts at most 512 KiB of feed text; native HTTP limits can be
stricter. Provider results cap at 20 sources per query before native tool bounds,
with titles capped at 240 characters and snippets at 1,600. HTML markup is removed
from snippets. Parser workers have a five-second resource timeout and are joined on
shutdown. This is not a model-generation deadline.

Qode gives the agent feedback when a retrieval repeats a request, returns the
same set of search links, or follows another failed or empty retrieval. The
feedback accompanies the tool result and leaves the next action to the agent.
Qode does not end a turn based on the number of retrievals. Native permissions
and cancellation still apply.

The research prompt asks the agent to identify what remains unresolved before
searching again, use primary evidence, and provide supported findings and
remaining gaps when it finishes. For longer tasks, it asks the agent to track
claims, source locations and conflicting evidence.

For NBA scores, Qode can show the dated ESPN JSON endpoint after a matching
search or when the agent tries an ESPN scoreboard or box-score route with an
explicit date. The endpoint suggestion is a candidate for the agent to fetch.
The complete game index appears only after a validated ESPN response.

Native provider settings remain a separate integration boundary. DeepSeek's
bundled credential-dependent search providers remain installed; the Qode default
does not invoke them. A future provider adapter can register with `ctx.web`
without changing model inference or interactive browser controls.

## Verification

Default parser/provider checks use no Internet, Chrome, user profiles or models.
Controlled native headless and web fixtures prove that search sources and fetched
page text reach the next model request before browser tools are loaded. Browser
interaction/approval and model/settings tests remain separate.

A manual check used the actual native HTTP provider and Qode RSS parser against
Bing on 2026-11-06, returning NBA and ESPN links. This verifies public retrieval,
not answer quality, freshness of a specific game's schedule, or a live LM Studio
model's tool choice. The native model requests in automated checks are simulated.
