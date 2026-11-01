# Harness profiles and adapters

Historical extension reference: alternative launchers are currently dormant. The
public CLI supports only Codex configure/verify and Codex terminal launches.

Keep three questions separate: whether an executable is available, how Qode
connects it to the local model, and which behavior has actually been verified.
No discovered version or saved result grants tools or permissions, pins a release,
or changes the harness's own session format. The browser Codex adapter is a
separate restricted integration.

## Use a profile first

For Responses, Chat Completions, or Anthropic Messages, use an existing custom
launcher and the fixed-upstream `ExternalModelRelay`. Update it with
`qode harness configure NAME`. This edits the executable, JSON argument list,
environment mappings, endpoint convention, version command, and optional
resume/image mappings without selecting it or launching anything.

For example, a harness whose documented interface uses OpenAI environment
variables and a `--model` argument could use:

```json
{
  "executable": "/absolute/path/to/harness",
  "args": ["--model", "{model}"],
  "env": {"OPENAI_BASE_URL": "{endpoint}", "OPENAI_API_KEY": "lmstudio"},
  "protocol": "openai",
  "version_args": ["--version"]
}
```

Match these fields to that harness's actual interface. The example is not a
universal argument convention. `protocol: "anthropic"` provides the server origin
without `/v1`. The relay supports model listing and the three inference routes.
Placeholders are literal substitutions, with structured arguments and no shell
evaluation. Use `version_args: []` if no safe version command exists. Resume and
attachments need explicit mappings or must use the harness's own interface.

## Add code when a profile is insufficient

Put protocol-specific behavior in a focused module under `local_harness/`, with
controlled-provider tests under `tests/`. Do not fork an upstream runtime solely
to map arguments or normalize a provider request.

For request-body differences on an existing route, subclass `ExternalModelRelay`
and pass a focused `transform` function to its constructor. Launch with
`run_external(config, profile, relay_factory=YourRelay, **options)`. This retains
the structured launcher, configured upstream, readiness checks, shared inference
lease, cancellation cleanup, explicit local authentication, and recovery journal.
Preserve tool definitions/results and protocol semantics that do not need changes.

Register the module's launch function in `harnesses.launch_selected`, before the
generic profile branch. It receives an already-resolved client model selection;
never re-read a newer global selection to silently redirect an open client.
Add the module and reused external source files to
`harness_evidence.ADAPTER_SOURCES[NAME]` so edits make earlier evidence stale.
Saved JSON profiles do not import arbitrary Python modules or execute shell code.

For new routes, response/event transformations, or another protocol, implement
and test the corresponding transport boundary explicitly. A launch profile alone
does not implement a new API. Retain fixed local routing, shared access before
readiness through cleanup, owned worker shutdown, and unresolved outcomes after
uncertain failures. Do not retry or select a fallback model automatically.

## Verify changes

Run deterministic tests against local controlled providers first. Exercise the
relevant request/response bodies, split streaming events, required headers,
upstream failures, interruption/disconnect, child exit, and cleanup. Keep native
permission decisions in the harness. Exercise new tool paths through the actual
harness with temporary fixtures rather than claiming advertised tools executed.

After the operator explicitly starts the server and loads a model, use
`qode harness verify NAME`, or add `--tools` for a file-read round trip. External
harnesses keep their usual UI, trust prompts, and approvals; exit normally after
the reply finishes. The SDK built-in check returns after one turn. A matching
assistant marker and confirmed response are required. The file-read probe also
requires an unpredictable file value in a tool result and the completed reply.
It performs no automatic permission bypass or model lifecycle operation.

Evidence records are private and separate from model recovery journals. They
record generation and optional file-read results, with images, resume, and
interruption explicitly not tested. An updated executable/version, model/settings,
profile, or registered adapter source no longer matches the old evidence. Native
configuration, project state, and model quality can change independently; these
are historical probe results, not a universal compatibility guarantee.

Record candidate harness versions, fixture checks, and live model results in
HANDOFF.md separately. Never publish fixture success as live LM Studio or GPU
verification. Selection, installation discovery, and `harness list` never send
a generation probe. Untested installed versions remain selectable.
