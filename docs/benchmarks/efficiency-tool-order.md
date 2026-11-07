# E10: stable discovery schema order candidate

Pinned DeepSeek 0.2.1-rc.5 sorts registered tools by name before the
`system-prompt/assemble` waterfall. Qode projects that array and appends its
own discovery schemas. `canonicalHeader` preserves array order; `headerEquals`
compares schemas in order. The pi-ai adapter maps them without sorting again.
The verified local Qwen template renders tool definitions before system text.
Adding the coding bundle therefore replaces the first `read` definition with
`bash`, invalidating most of the earlier tool prefix.

This candidate uses the existing native request header to retain the order of
still-admitted tools, using their current definitions. Newly admitted tools follow
in the current assembly's canonical order. Removed tools stay removed; schema
changes remain visible. There is no new state store, registry, agent loop or
native runtime patch. First requests, eager/PTC/custom/subagent exclusions,
collisions and native permission checks retain their existing behavior.

The 51 captured requests from the earlier quality matrix contain four discovery
transitions. Offline rendering with the verified template changed the common
prefix from 120 to 2,343 characters in all four cases. Schema sets were identical.
These are Python Jinja counterfactuals with local JSON formatting. Token counts,
backend checkpoint reuse and completed-task performance require separate tests.
A bounded read-only SDK tokenizer probe then confirmed a 32-to-639-token shared
prefix increase for all four transitions, with unchanged total counts. Its
character prefixes were 124 and 2,471, reflecting the SDK renderer's formatting.
No generation or model operation was part of that probe. Evidence:
`e10-ordering/tokenized-prefixes-a.json`.

The matching upstream backend source creates recurrent checkpoints at user
boundaries and near the end of a prompt, skipping ordinary middle-of-prompt
checkpoints. Restoration requires a retained checkpoint before the changed
position. See the pinned [checkpoint selection and creation code](https://github.com/ggml-org/llama.cpp/blob/b49650adb/tools/server/server-context.cpp#L3350).
The extra shared tool prefix still ends inside the system preamble, before the
first user boundary. This predicts no usable checkpoint for these transitions;
it does not prove the installed engine's behavior. A counterbalanced live
prefill-only probe is prepared. Its deliberate one-token caps cannot establish
answer quality or completed-task speed.

Pure checks cover removed tools, updated schemas, custom names, unknown prior
names, duplicate prior names and immutable inputs. A controlled native terminal
check verifies unchanged initial schema prefix after discovery, real shell
execution, follow-up and resume. Actual Standard web integration verifies the
wire prefix after browser discovery, plus existing authenticated settings,
model changes, eager/lazy transitions, streaming progress and browser controls.
All these checks use private state and controlled providers. No real model
inference or user-interface restart has been performed for this candidate.

Evidence and the root-only tokenizer command are under
`~/outputs/qode-response-efficiency/e10-ordering/`. Prefix length is a hypothesis
for cache reuse, not evidence of a speedup. Tool ordering can also affect model
choices; acceptance needs the independent task-quality and latency comparison.
