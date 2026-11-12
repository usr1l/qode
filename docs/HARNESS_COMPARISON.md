> Historical design research. Qode now uses DeepSeek Harness; current integration details are in [DEEPSEEK_RUNTIME.md](DEEPSEEK_RUNTIME.md).

The current Qode/Codex efficiency comparison and November 6 measurements are in
[EFFICIENCY_AUDIT.md](EFFICIENCY_AUDIT.md). The evidence below remains historical.

# Historical Codex and Pi selection evidence

Current direction, 2026-11-01: Codex is the sole supported harness. The comparison
below records historical evaluation, not current launcher availability.


Reviewed 2026-10-23, user-local date. Codex is the selected first integration runtime; Pi remains an alternative if its measured behavior better meets the application's requirements. This is an integration decision, not a universal benchmark ranking.

## Our local comparison

[Saved report](/C:/Users/zheng/Documents/Codex/2026-10-23/harness-comparison/report/report.html), with raw runs and settings beside it. These are machine-local artifacts outside Git.

The matched compact test used Qwen3.8-27B UD-Q4_K_M, medium reasoning, 32K context, and serial inference. Codex CLI 0.163.0 and Pi 1.4.0 each passed eight hidden repair checks and both public tests. Codex took about 152 seconds; Pi took 170. Pi also completed the session-recall/read-only probe. Codex restored its native conversation history but timed out before answering the follow-up. An earlier zero-inference adapter error was corrected and excluded.

This was one small trial. Neither harness attempted a forbidden write in the policy probe, so unchanged files did not establish rejected-operation enforcement. Long-context compaction, 128K agent workflows, and representative application work remained untested. Pi's larger 16/16 repair was not a matched completed phase and is recorded separately.

## Public comparisons

[Databricks, July 8, 2026](https://www.databricks.com/blog/benchmarking-coding-agents-databricks-multi-million-line-codebase) held model and reasoning effort constant on tasks from private engineering changes. Pi used about one-third as much context per turn at comparable quality. Private tasks and incomplete trial details limit replication; context or API-cost savings do not establish an equal local speedup.

[OpenBench, July 2, 2026](https://github.com/minghinmatthewlam/openbench/blob/main/RESULTS.md) published a three-task, five-trial GPT-5.5-medium comparison with executable graders and raw results. Pi and Codex both passed 15/15; mean times were 16.43 and 48.28 seconds. Easy tasks, one host/day, and cloud inference limit transfer to this laptop.

[d1-m4ss, August 2026](https://github.com/d1-m4ss/harness-benchmark) reported a same-model GPT-5.6 Luna medium bugfix series in which both passed 3/3; Codex's median was about 108 seconds and Pi's 141. Customized prompts/integrations and withheld raw sessions limit generalization. It counters a universal Pi speed advantage.

[Daniel Vaughan, April 19, 2026](https://codex.danielvaughan.com/2026/04/19/does-pi-outperform-codex-cli-for-local-models/) compared older harnesses on one local Ollama/GB10 coding task. Pi took 266 seconds versus default Codex's 569 with Gemma 4 31B, but 172 versus 170 with Qwen3-Coder-Next. Agent-generated tests, no reported repetitions, and a work-directory failure in another row limit quality conclusions.

## Integration choice

Codex supplies native turns, session persistence, context handling, permissions, and a documented local interface. The [Python SDK](https://learn.chatgpt.com/docs/codex-sdk) is another supported route, but a compatible SDK/runtime pair must be verified. This application uses the CLI's stdio app-server interface directly to retain its Python standard-library deployment. The [app-server documentation](https://learn.chatgpt.com/docs/app-server) labels parts of that surface experimental; capability checks and native-protocol tests verify compatibility, particularly for the empty-environment tool restriction used here. The earlier evaluation pinned 0.163.0; current startup no longer requires that exact release.

[Pi](https://github.com/earendil-works/pi) offers RPC and a TypeScript SDK and remains embeddable. Reconsider it if Codex cannot meet the application's controls, local-provider compatibility, or response-time requirements. The original comparison did not establish general rankings or validate the later built-in chat and custom launcher integrations.
