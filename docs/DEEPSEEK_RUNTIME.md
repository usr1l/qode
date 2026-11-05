# DeepSeek Harness integration

Qode launches the native DeepSeek Harness web and headless profiles. It does not
embed a second agent loop or reimplement DeepSeek's tools, approvals, sandbox,
compaction, workspace picker, image composer, or session persistence.

The tested private distribution is `@deepseek-ai/dsh` 0.2.1-rc.5, installed by
`setup.sh` or `qode harness configure`. Its dependency lock is under
`scripts/deepseek_runtime/`. Startup never downloads packages. A version change
requires adapter verification. Upstream is a developer preview with breaking
changes: https://github.com/deepseek-ai/deepseek-harness.

## Process and configuration ownership

`deepseek_launch.py` creates a private per-launch JSON/YAML overlay. It selects
`qode-local`, sets the loaded instance's context/output metadata, configures Chat
Completions through an ephemeral loopback relay, and disables provider retries.
The overlay is deleted after the child exits. Ordinary native profile files stay
under `state_dir/deepseek/profiles/`; Qode does not overwrite user plugin patches.
Explicit launch overlays take precedence for Qode's provider/default selection.
DeepSeek retains each existing conversation's model selection. A different model
in an old session produces an explicit readiness/model error, not silent routing.

The web `standard` preset and headless base mount separate tool/compaction trees.
Shared edits must cover both. The [2026-11-05 defaults audit](DEFAULTS_AUDIT.md)
found that native compaction headroom defaults to 65,536 tokens, incompatible
with Qode's current 64K/2K and fresh 32K/4K profiles. The pressure handler warns
and continues without compaction; no correction is implemented yet. LM Studio's
base prediction settings also report thinking enabled and `truncateMiddle`,
neither explicitly overridden by Qode's HTTP path. Long-context behavior remains
unverified. Provider retry count zero does not disable native compaction/image
recovery workflows that can rebuild and repeat a request.

`model_relay.py` reuses `http_relay.py`. It holds shared access before readiness
checks until request cleanup, caps output, applies Qode temperature, and keeps
the upstream fixed. Incoming cloud credentials are discarded. Optional
`QODE_MODEL_API_KEY` authenticates only to the local server. The relay forwards
tool schemas/results without an allowlist. A lost final response retains an
uncertain inference record, even if DeepSeek says the local task was interrupted.

The web process alone holds the browser lease. Headless tasks hold no lifetime
lease and can run concurrently. The parent owns the child process group, forwards
signals, waits for exit, and closes all relay workers. Startup does not load models.

## Narrow private runtime patches

Upstream has a mandatory five-minute provider-idle watchdog and its OpenAI SDK
interprets zero as an immediate timeout. `deepseek_runtime.py` adds an explicit
zero/no-timeout setting to those paths. The provider uses zero; nonzero behavior
is preserved. The Node preload sets HTTP headers/body timeouts to zero while
retaining a ten-second connection timeout. SDK retries are already zero upstream;
the profile also sets agent retry count to zero. Background model-generated
session titles are disabled because that plugin has a separate fixed deadline;
DeepSeek's fallback titles remain available.

Patches validate expected source text and package identity before writing, are
idempotent, and apply only to Qode's private installation. They never modify a
user's global runtime. Reinstalling applies them again. They do not change tool
permissions. Telemetry is disabled with DeepSeek's supported environment switch.

## Interfaces and limitations

`qode` / `qode web` open DeepSeek's authenticated loopback web app. Open the
complete tokenized address printed by DeepSeek. The browser exchanges that token
for a cookie. Choose a workspace there; terminal tasks use the invoking directory.

`qode chat "task"` runs one headless task and prints the final answer. Upstream
streams reasoning diagnostics to stderr. `qode resume ID --prompt "continue"`
continues a native DeepSeek session; `qode resume` opens the web session picker.
Use the web composer for attachments. There is no interactive terminal TUI or
CLI attachment mapping in this integration. Unknown Codex session IDs are not
converted to DeepSeek sessions. The native headless runner also rejects sessions
carrying a web agent preset; shared history storage does not establish cross-profile
resume compatibility. Legacy histories remain on disk.

The previous custom browser, reload supervisor, Codex RPC/Responses adapter,
branding patches, and build tooling were retired. The old browser permission and
network controls are not DeepSeek controls. The relay coordinates only its own
requests; it does not constrain native tools, user-added providers, or process-wide
network access. There is no automatic hosted-model fallback.

## References

- [Native launch profiles](https://github.com/deepseek-ai/deepseek-harness/blob/master/apps/cli/reference/README.md)
- [Provider configuration](https://github.com/deepseek-ai/deepseek-harness/blob/master/docs/user/guide/providers.md)
- [Plugin architecture](https://github.com/deepseek-ai/deepseek-harness/blob/master/docs/architecture.md)

Implementation decisions were checked against the installed 0.2.1-rc.5 package;
upstream master documentation can change independently.
