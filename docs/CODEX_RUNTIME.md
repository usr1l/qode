# Branded Codex runtime

Qode maintains a small presentation patch on the pinned Codex source. The
integration gap is that Codex 0.163.0 compiles its header, composer placeholder,
and onboarding labels into the terminal executable; these labels have no
branding configuration option. Qode continues to use the native terminal,
agent lifecycle, protocol, and saved history.

`patches/codex/manifest.json` pins the upstream repository, release tag, exact
commit, Rust toolchain, branding revision, and patch checksum.
`patches/codex/qode-branding.patch` changes the visible header, prompt
placeholder, and relevant `/init` and `/permissions` descriptions to Qode.
Runtime version output, protocols, configuration keys, and upstream attribution
remain intact. Other upstream messages may still name Codex when referring to
its runtime or integrations.

## Build and install

Building requires Linux, Git, Rust 1.95.0, a C/C++ compiler, Make, pkg-config,
and the native libraries required by the pinned source. Running an installed
binary does not require Rust. Cargo downloads the locked dependencies on the
first build. This is separate from LM Studio and does not load a model.
The first build compiles the full runtime and dependency graph; subsequent
branding-only builds of the same version reuse those cached dependencies.

From the repository root:

```bash
python3 scripts/build_codex.py
```

The default uses one compiler job to limit memory demand. `--jobs N` changes
that count. The build uses the optimized release profile with LTO disabled,
debug information removed, symbols stripped, and 16 codegen units. All other
release settings retain their upstream defaults.

The builder uses Cargo from PATH or a private toolchain at
`~/.cache/qode/codex-build/cargo/bin/cargo`. `--cargo PATH` selects another
installation. The initial laptop build installed Rust into this private cache
without changing the shell profile or system packages. If no toolchain exists,
install the pinned Rust toolchain before running the builder.

Source and compiler artifacts stay in `~/.cache/qode/codex-build`. Installed
runtime files stay in
`~/.local/share/qode/runtimes/0.163.0-qode.1/`: the executable, upstream LICENSE
and NOTICE, and `build.json` containing source/patch identifiers and binary hash.
They are outside Git. `--cache-dir` and `--install-dir` override these paths.
The builder refuses a mismatched source checkout, patch checksum, dependency
lockfile, existing executable symlink, or foreign runtime installation.

The upstream release changes workspace package versions to 0.163.0 in
Cargo.toml while leaving 0.0.0 in Cargo.lock. The builder normalizes only
source-less workspace version labels. Both original and normalized lockfile
hashes are pinned. External crate versions, sources, checksums, and Git revisions
remain unchanged, and compilation uses `cargo build --locked`.

## Select the runtime

First run the native fake-provider checks with the candidate executable:

```bash
QODE_EXPECT_BRANDING=1 \
CODEX_NATIVE_TEST_EXECUTABLE="$HOME/.local/share/qode/runtimes/0.163.0-qode.1/codex" \
  python3 -m unittest discover -s tests -v
```

Only after those checks and the terminal branding check pass, set `executable`
in `~/.config/local-llm-harness/config.json` to that candidate's absolute path.
Restart Qode to use it. Existing sessions keep their running executable until
they exit. A model identifier such as `qode` remains a separate server alias;
changing the executable does not select or load a model.

The application still checks the exact Codex version and disabled features.
The branded binary reports `codex-cli 0.163.0` for protocol compatibility.
The UI's displayed version identifies the underlying Codex release; the
branding revision is recorded separately in the build manifest.

## Adopt an upstream update

Updating the general npm Codex installation does not touch Qode's separately
installed runtime. Updates to this source build are explicit:

1. Inspect the candidate release and update the source/toolchain pins.
2. Rebase the branding patch and review its complete diff. Update checksums and
   increment the branding revision when changing the patch.
3. Review any lockfile normalization required by the candidate release.
4. Build into a new versioned runtime directory. Patch failures stop the build;
   the builder does not silently install an unbranded candidate.
5. Repeat native protocol, tool-boundary, cancellation, resume, and branding
   checks before updating the saved executable path and runtime compatibility
   pin. Keep the previous binary available for rollback.

Changes to Codex's tools or protocol require more than a cosmetic patch rebase.
Preserve the explicit model lifecycle, local provider routing, unlimited
generation duration, and selected permission policy during those upgrades.

The upstream build procedure is documented in the pinned source's
`docs/install.md`. The official [configuration reference](https://learn.chatgpt.com/docs/config-file/config-reference)
documents the startup update check that Qode disables independently.
