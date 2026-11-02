# Optional upstream Codex integration

Codex is the only active Qode terminal harness and remains the browser backend.
Alternative implementation code is removed; saved data remains preserved. Qode accepts upstream
Codex without an exact version pin. Sources and license are in
[openai/codex](https://github.com/openai/codex).

Setup configures Codex directly on fresh installs and reruns, with the normal
settings backup. The CLI always routes terminal launches to Codex, including
legacy configurations naming another harness. A Qode-branded derivative remains
planned; the historical 0.163.0 patch has not been rebased or reactivated.
Native tools, permissions, license notices, and histories remain intact.

`qode setup` or `qode harness configure codex` checks the configured executable.
It recognizes upstream Codex version output without rejecting other releases.
If the executable is missing, the chooser offers a private install:

```bash
npm install --prefix "$HOME/.local/share/qode/codex" --no-audit --no-fund @openai/codex
```

The executable then lives at
`~/.local/share/qode/codex/node_modules/.bin/codex`. Without an explicit saved
or environment selection, discovery prefers `codex` on PATH, then this private
installation, then the older private 0.163.0 installation as a fallback. Explicit
paths retain their precedence. Existing private binaries and native history are
preserved. Ordinary startup does not install or upgrade Codex. The chooser never
upgrades or replaces a global installation. Linux Node/npm
must be selected inside WSL rather than inherited Windows launchers.

Native state remains in `state_dir/codex`, with the existing provider identity,
writer locks, and session IDs. This Qode-specific `CODEX_HOME` is separate from
the user's general Codex profile. Browser history and terminal resume share these
sessions, including terminal sessions opened in other project directories.
Changing terminal harness does not migrate history.

`local_harness/codex_launch.py` starts the installed CLI directly in the caller's
current directory. Codex reads native settings from `state_dir/codex/config.toml`
and trusted project configuration, using the normal HOME and environment. Its own
tools, MCP servers, plugins, project instructions, approvals, and sandbox are
managed by Codex. Qode supplies no terminal tool allowlist, disabled-feature flags,
restricted model catalog, blanket approval setting, or control-protocol bridge.
Native resume can ask whether to use the saved or current working directory.
See the official [CLI reference](https://learn.chatgpt.com/docs/cli/reference) and
[configuration reference](https://learn.chatgpt.com/docs/config-file/config-reference).

Per-process overrides select the local provider/model, context/compaction settings,
reasoning effort, and disabled telemetry. `--no-daemon` keeps the process and local
provider connection scoped to this launch. The provider routes through Qode's
fixed-upstream model relay. It still checks the selected model's readiness, holds
shared inference access, and preserves unresolved outcomes. It does not restrict
the harness's tools or process/network access. The configured model and server
must already be available; Qode never starts them implicitly or selects a fallback.

First terminal launch recognizes the previous Qode-generated restrictive
`config.toml` and atomically renames it to a unique
`config.toml.before-native-terminal-*` backup. Its old permissions are retired
with the rest of that generated configuration, so native defaults apply. Native
user configuration that does not match the old generated signature is retained.
No sessions, models, global Codex settings, or installed binaries are removed.
Browser startup no longer writes this shared native configuration file.

The browser continues to use `local_harness/runtime.py`, with its existing
chat-only tool restrictions, isolated environment, and private workspace. These
settings are passed to each browser child process, including `environments=[]`.
Browser startup checks configuration, active feature controls, and app-server
initialization. Removed feature flags are compatibility metadata, not proof of
disabled tools. Keep browser refusal checks separate from terminal tool execution.

`local_harness/relay.py` owns Codex instruction/output/temperature/effort adaptation
over `http_relay.py`; it preserves tool definitions and tool results. Native
interruption precedes forced process cleanup. A missing upstream final result
retains an uncertain inference reservation even when native Codex confirms its
own interruption. There is no generation deadline or idle-terminal model lease.

Browser startup and history share `local_harness/codex_rpc.py`. It retains stdin until the
initialize response arrives, bounds responses and read-only waits, rejects host
action requests, and finishes its owned process/readers on every exit. Closing
stdin immediately after sending initialize can lose the reply in asynchronous
Codex startup. These bounded checks are separate from generation, which has no
total deadline.

For upgrades, recheck native terminal tool execution and permission configuration,
browser action refusals, history/resume, images, long prefill, interruption/recovery,
compaction, and concurrent clients.
Use a candidate installed separately from the user's normal Codex:

```bash
CODEX_NATIVE_TEST_EXECUTABLE=/path/to/candidate/codex python3 -m unittest discover -s tests -v
```

There is no promise that every release supports Qode's integration. Unsupported
configuration, features, or protocol behavior produce errors at the relevant
check. The terminal tests expect upstream **OpenAI Codex** labels. Successful fake-provider
checks establish integration behavior, not real model quality or GPU cancellation.

## Historical branded build

`patches/codex/` and `scripts/build_codex.py` retain the old source/patch provenance
for historical reproducibility. They are retired from the supported setup path.
Existing caches, binaries, and conversations are not deleted. Legacy settings
that name `0.163.0-qode.*` preserve that path in `legacy_codex_executable` during
migration; setup saves a backup before replacing the settings file. No branding
patch is applied by setup or by the supported npm installation.
