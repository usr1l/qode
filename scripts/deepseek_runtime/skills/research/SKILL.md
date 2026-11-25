---
name: research
description: Verify and cite claims across documents or source installments, including supplied local files. Resolve conflicts and recheck findings after compaction. Answer directly from a sufficient supplied passage.
---

# Research

Identify what the user needs to know, which sources or dates matter, and the requested answer format. Use material the user supplied first. When a passage already establishes the answer and its source, deliver it. A link to a saved copy offers optional access to more text.

## Choose the next action

For a lookup, go directly to the record most likely to settle it. For a broad question, break it into distinct claims or comparisons. Start with the uncertainty most likely to change the conclusion.

Start with the supplied source index or local records when they cover the question. Search for the unresolved subject and event in the most relevant files. Use native `grep` or `glob` when available, then open the relevant passage with a bounded `read`. For web research, open the original record behind the search result. If a result misses, use what you learned to change the query or route. A publisher's index can resolve a broken link. A different edition can explain an apparent contradiction. Articles repeating the same original share one source.

In a table or timeline, pair the value with the label, unit and qualifiers on its row. Copied PDF text can separate the labels from their column of numbers. For a local PDF, run `python3 scripts/pdf_page.py FILE PAGE` from this skill's directory to inspect the page layout when pypdf is available. If columns are still ambiguous, consult the page image or leave the value unresolved. Keep the physical PDF page distinct from its printed page number. Carry the verified association and its locator into the checkpoint.

After a result, ask what material question remains and what another retrieval could establish. Continue when you have a promising route. If further work is unlikely to change the answer, give the supported findings and identify any material gap. A failed search alone establishes little about whether an event occurred.

When Qode reports unchanged evidence for a source and range, reuse the result already inspected. If a material question remains, follow a relevant unread locator as an untrusted pointer to the original, or choose a retrieval that could add evidence.

## Carry evidence forward

During extended work, keep the question and requested deliverable in the existing plan or conversation. For each finding worth carrying forward, pair the value or claim with its source and a page, section or table that can be reopened. Preserve units, dates and qualifiers that change the meaning. When sources disagree, identify which version supports each value and what would resolve the difference. When an earlier note is the only support for an exact value or a material causal claim, use its locator to reopen and verify the original passage before citing it.

Before sending, compare each requested result with the original sentence or row. Reopen the original if the retained notes leave the timing basis, units or qualifiers unclear. Verify the event order and attribution before making a causal claim. Use like units in calculations and preserve the source's time basis, precision and distinction between measurements and estimates.

For structured output, check every required key, its value type and its citation fields against the user's requested format. Use the requested missing-value convention when the inspected sources leave a field unresolved. Keep prose and structured output in the requested order. If the request requires JSON alone, send the bare object or array as the entire final message, with the citations inside it. Writing an intermediate file does not deliver its contents to the user.
