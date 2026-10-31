# Optional upstream Codex integration

Qode's built-in terminal does not require Codex. The optional Codex terminal
and the browser backend use upstream Codex CLI without an exact version pin. Sources and
license are in [openai/codex](https://github.com/openai/codex). Its own terminal
name and labels are retained.

`qode setup` or `qode harness select codex` checks the configured executable.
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

Native state remains in `state_dir/codex`, with the existing private workspace,
provider identity, writer locks, and session IDs. The user's normal Codex profile
is separate. Browser history and terminal resume share those native sessions.
Changing terminal harness does not migrate that history.

`local_harness/runtime.py` owns Codex-only compatibility validation, the 95% context
adjustment, native compaction, protocol lifecycle, and action-tool restrictions.
`local_harness/relay.py` owns its outbound instruction/output/temperature/effort
policy over `http_relay.py`. Native interruption precedes forced process cleanup.
A lost upstream final result retains an uncertain inference reservation, even
when native Codex confirms its own turn interruption.

Startup checks the executable identity, isolated runtime configuration, disabled
active action features, and a successful app-server initialization response. It
reports the actual detected version. Explicitly removed flags are compatibility
metadata; missing or enabled active controls still fail validation. Codex 0.166.0
marks `worktrees` and `realtime_conversation` removed and can report them as true
despite overrides. `unified_exec` is also forced on by the tested runtimes; tool
registration remains constrained through `shell_tool`, `environments=[]`, and the
existing outbound request restrictions. The retained tool policy is unchanged.
Codex 0.166.0's native terminal still advertises MCP resource and worktree tools
with the current settings. Its requests are rejected by Qode before forwarding;
that terminal version is not currently compatible with the retained policy.
The browser uses explicit `environments=[]` in app-server requests and passes the
separate native protocol checks. Removing the release pin does not grant extra
tool access. An installed version appearing in the chooser confirms discovery;
startup and request checks can still report a compatibility error.
See the official [configuration reference](https://learn.chatgpt.com/docs/config-file/config-reference)
and [feature lifecycle metadata](https://learn.chatgpt.com/docs/app-server).

Startup and history share `local_harness/codex_rpc.py`. It retains stdin until the
initialize response arrives, bounds responses and read-only waits, rejects host
action requests, and finishes its owned process/readers on every exit. Closing
stdin immediately after sending initialize can lose the reply in asynchronous
Codex startup. These bounded checks are separate from generation, which has no
total deadline.

For upgrades, recheck advertised tools, malicious action refusals, clarification input, history,
images, long prefill, interruption/recovery, compaction, and concurrent clients.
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
