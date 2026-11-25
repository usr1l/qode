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

Qode compares successful reads with trustworthy output for the same source and
requested range. The advisory reports the observed lines or full response.
Native file reads and bounded single-file `head` or `cat … | head` calls can
match across syntax. Search comparisons include returned evidence as well as
source identities. Separate hints cover consecutive failures and scoped empty
searches.

An unchanged read may include up to three untrusted locators from structured
search results in the current turn. An exact grep line stays eligible until a
trustworthy read covers it. Qode can give one follow-up for newly surfaced unread
locators during an otherwise unchanged repeat. The model chooses whether to
follow a lead, change method or present its findings. Retrieval counts do not
end a turn. User cancellation and native permissions still apply.

The bundled research skill advertises when source verification, conflicting
accounts or a long investigation warrant loading it. Its description also tells
the agent how to handle an excerpt that already answers the question. Once
loaded, the skill guides the agent to preserve source locators, qualifiers
and unresolved differences and to deliver requested data and citations in
the final message. A user can load it explicitly with `/research`. After
compaction the native catalog permits the agent to reload it as needed.
For a PDF with separated table columns, the skill includes an optional
page-layout reader for local files. It uses an installed pypdf with layout
extraction and takes a one-based physical page number. Image-only pages need
inspection of the original scan.
See the [research skill](../scripts/deepseek_runtime/skills/research/SKILL.md).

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
