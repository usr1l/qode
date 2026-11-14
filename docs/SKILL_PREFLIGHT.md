# Skill prerequisites

`qode skills check NAME` inspects a skill without invoking it. The default mode
uses DeepSeek 0.2.1-rc.5's `SkillRegistry` and watcher-free
`FileSystemSkillProvider`. Its filesystem discovery, YAML parsing, duplicate-name
precedence and invocation flags remain native. Qode does not parse a second
skill catalog or infer dependencies from the instruction body.

Filesystem-only inspection includes the native project `.dsh/skills` and
`.agents/skills` roots, the Qode native state's user skill root, and the native
agent home. It does not mount runtime, custom-plugin, remote or preset-scoped
providers. Its output states that coverage. Explicitly selected additional roots
can be supplied to the Python inspection API. No skill script, user plugin,
provider generation or model operation is started by this mode.

Use `--session ID` to inspect an existing idle terminal conversation through
native control. The authenticated web conversation panel exposes the same
native-registry check. Session inspection resolves the winning skill in that
agent's scope. Disabled user/model invocation flags remain visible without
changing them. Inspection never invokes `skill`, `load_tools` or `search_tools`.

`qode skills list`, with optional `--session ID`, lists bounded native winning
definitions using the same registry and precedence. `qode.skill-list` version 1
retains descriptions, source, provider and invocation flags. Listing does not
read prerequisite metadata or run checks. The authenticated web panel lists
skills before explicit selected checks, and refreshing clears old check results.
Filesystem-only listings state their provider coverage.

Skills may declare bounded prerequisites in their ordinary native `metadata`:

```yaml
---
name: example-skill
description: Example with explicit prerequisite declarations.
metadata:
  qode_preflight:
    version: 1
    executables: [python3]
    files: [scripts/helper.py]
    tools: [read, bash]
    capabilities: [scoped-edits, tool-recovery]
---
```

Each optional list holds at most 64 distinct strings. An omitted list is
undeclared; an empty list explicitly declares no requirements of that type.
Executable names cannot contain command arguments or paths. Helper files must
stay inside the native skill resource directory, including after symlink
resolution. Preflight checks presence/readability, without reading helper bodies
or launching executables. Dependency versions and actual behavior remain
untested.

Native session checks compare declared tool names with the scoped native
registry and the last admitted request. Registered tools absent from that
request appear as deferred. Before any admitted request, registration alone
does not establish the next request's projection. PTC exposes a transport;
preflight leaves nested SDK admission untested. Neither registration nor previous
admission establishes a permission grant. An offline check leaves tools
uninspected.

`--report PATH`, or an explicitly selected evaluator report in the web panel,
reads Task 2's versioned capability report through
`local_harness.capability_reports`. That reader owns schema validation, case
status, identity matching and freshness. Reports never authorize an action.
Missing cases or unselected reports remain untested. Changed model/profile,
runtime or loaded settings and old evidence remain stale. A recorded pass with
unverified current identity remains untested. The native shared-model summary
does not expose every actual load setting, so report passes cannot establish
current capability from that partial identity alone.

Results use `qode.skill-preflight`, version 1. Status `checked` means the declared
checks passed within their reported coverage. `limited` means a requirement or
observation remains undeclared, deferred or untested; `blocked` records missing,
invalid or failed declared prerequisites. `not-found` and `invalid-metadata` are
explicit outcomes. These finite checks do not establish universal skill or
model capability.

Implementation: [shared prerequisite checks](../local_harness/skill_preflight.py),
[native filesystem adapter](../scripts/deepseek_runtime/skill-preflight/filesystem.mjs),
and [native session/web adapter](../scripts/deepseek_runtime/skill-preflight/index.mjs).
The adapters pin the inspected native service contract to DeepSeek 0.2.1-rc.5.
