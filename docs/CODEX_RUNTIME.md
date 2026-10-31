# Optional upstream Codex integration

Qode's built-in terminal does not require Codex. The optional Codex terminal
and the browser backend require upstream Codex CLI **0.163.0**. Sources and
license are in [openai/codex](https://github.com/openai/codex). Its own terminal
name and labels are retained.

`qode setup` or `qode harness select codex` checks the configured executable.
If no compatible executable exists, the chooser offers a private install:

```bash
npm install --prefix "$HOME/.local/share/qode/codex/0.163.0" --no-audit --no-fund @openai/codex@0.163.0
```

The executable then lives at
`~/.local/share/qode/codex/0.163.0/node_modules/.bin/codex`. Configuration loading
prefers this private installation when no executable was explicitly saved.
An explicit compatible path remains supported. Version mismatch reports an
error; it never upgrades or replaces a global installation. Linux Node/npm
must be selected inside WSL rather than inherited Windows launchers.

Native state remains in `state_dir/codex`, with the existing private workspace,
provider identity, writer locks, and session IDs. The user's normal Codex profile
is separate. Browser history and terminal resume share those native sessions.
Changing terminal harness does not migrate that history.

`local_harness/runtime.py` owns Codex-only executable validation, the 95% context
adjustment, native compaction, protocol lifecycle, and action-tool restrictions.
`local_harness/relay.py` owns its outbound instruction/output/temperature/effort
policy over `http_relay.py`. Native interruption precedes forced process cleanup.
A lost upstream final result retains an uncertain inference reservation, even
when native Codex confirms its own turn interruption.

For upgrades, keep the pin until fake-provider protocol and PTY checks pass.
Recheck advertised tools, malicious action refusals, clarification input, history,
images, long prefill, interruption/recovery, compaction, and concurrent clients.
Use a candidate installed separately from the user's normal Codex:

```bash
CODEX_NATIVE_TEST_EXECUTABLE=/path/to/candidate/codex python3 -m unittest discover -s tests -v
```

The terminal tests expect upstream **OpenAI Codex** labels. Successful fake-provider
checks establish integration behavior, not real model quality or GPU cancellation.

## Historical branded build

`patches/codex/` and `scripts/build_codex.py` retain the old source/patch provenance
for historical reproducibility. They are retired from the supported setup path.
Existing caches, binaries, and conversations are not deleted. Legacy settings
that name `0.163.0-qode.*` preserve that path in `legacy_codex_executable` during
migration; setup saves a backup before replacing the settings file. No branding
patch is applied by setup or by the supported npm installation.
