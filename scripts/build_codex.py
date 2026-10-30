#!/usr/bin/env python3
"""Build and install Qode's pinned, branded Codex runtime separately from npm."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "patches/codex/manifest.json"


def digest(data):
    return hashlib.sha256(data).hexdigest()


def normalize_lockfile(data, version):
    """Release tags update Cargo.toml before updating local lockfile versions."""
    blocks = re.split(r"(?=^\[\[package\]\]$)", data.decode(), flags=re.M)
    return "".join(
        block.replace('version = "0.0.0"', f'version = "{version}"', 1)
        if block.startswith("[[package]]") and "\nsource = " not in block
        and '\nversion = "0.0.0"\n' in block else block for block in blocks
    ).encode()


def run(arguments, *, cwd=None, env=None, capture=False):
    return subprocess.run(arguments, cwd=cwd, env=env, check=True,
                          capture_output=capture).stdout


def prepare_source(cache, manifest):
    source = cache / ("codex-" + manifest["version"])
    if not source.exists():
        run(["git", "clone", "--depth", "1", "--branch", manifest["upstream_ref"],
             manifest["upstream_repo"], str(source)])
    commit = run(["git", "rev-parse", "HEAD"], cwd=source, capture=True).decode().strip()
    remote = run(["git", "remote", "get-url", "origin"], cwd=source, capture=True).decode().strip()
    if commit != manifest["upstream_commit"] or remote != manifest["upstream_repo"]:
        raise ValueError("Cached source does not match the pinned upstream commit and repository")
    if run(["git", "ls-files", "--others", "--exclude-standard"], cwd=source, capture=True).strip():
        raise ValueError("Cached source contains untracked files; use a clean build cache")
    expected_diff = b""
    for item in manifest["patches"]:
        patch = MANIFEST.parent / item["file"]
        if patch.parent.resolve() != MANIFEST.parent.resolve() or digest(patch.read_bytes()) != item["sha256"]:
            raise ValueError("Branding patch path or checksum does not match its manifest")
        check = subprocess.run(["git", "apply", "--reverse", "--check", str(patch)], cwd=source,
                               capture_output=True)
        if check.returncode:
            run(["git", "apply", "--check", str(patch)], cwd=source)
            run(["git", "apply", str(patch)], cwd=source)
        expected_diff += patch.read_bytes()
    actual_diff = run(["git", "diff", "--", ".", ":(exclude)codex-rs/Cargo.lock"], cwd=source, capture=True)
    if actual_diff != expected_diff:
        raise ValueError("Cached source contains changes outside the tracked branding patch")
    original = run(["git", "show", "HEAD:codex-rs/Cargo.lock"], cwd=source, capture=True)
    normalized = normalize_lockfile(original, manifest["version"])
    if (digest(original) != manifest["upstream_lockfile_sha256"]
            or digest(normalized) != manifest["normalized_lockfile_sha256"]):
        raise ValueError("Upstream lockfile no longer matches the reviewed release normalization")
    lockfile = source / "codex-rs/Cargo.lock"
    if lockfile.read_bytes() not in (original, normalized):
        raise ValueError("Cached lockfile contains unreviewed dependency changes")
    lockfile.write_bytes(normalized)
    return source


def install_binary(source, destination, manifest):
    binary = source / "codex-rs/target/release/codex"
    version = run([str(binary), "--version"], capture=True).decode().strip()
    if version != "codex-cli " + manifest["version"]:
        raise ValueError("Built runtime reports an unexpected version: " + version)
    if (destination / "codex").is_symlink():
        raise ValueError("Refusing to replace an existing executable symlink")
    if (destination / "codex").exists() and not (destination / "build.json").is_file():
        raise ValueError("Install directory contains a runtime not owned by this builder")
    destination.mkdir(parents=True, exist_ok=True)
    for filename in ("LICENSE", "NOTICE"):
        shutil.copyfile(source / filename, destination / filename)
    executable = destination / "codex"
    descriptor, name = tempfile.mkstemp(prefix="codex.", dir=destination)
    os.close(descriptor)
    temporary = Path(name)
    try:
        shutil.copyfile(binary, temporary)
        temporary.chmod(0o700)
        temporary.replace(executable)
    finally:
        temporary.unlink(missing_ok=True)
    provenance = {**manifest, "binary_sha256": digest(executable.read_bytes()),
                  "build_profile": "release, lto=false, debug=0, strip=symbols, codegen-units=16"}
    (destination / "build.json").write_text(json.dumps(provenance, indent=2) + "\n")
    return executable


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cache-dir", type=Path, default=Path.home() / ".cache/qode/codex-build")
    parser.add_argument("--install-dir", type=Path, help="Separate runtime directory; never the npm installation")
    parser.add_argument("--cargo", help="Rust Cargo executable, if not installed on PATH")
    parser.add_argument("--jobs", type=int, default=1, help="Concurrent compiler jobs (default: 1)")
    args = parser.parse_args(argv)
    if args.jobs < 1:
        parser.error("--jobs must be positive")
    try:
        manifest = json.loads(MANIFEST.read_text())
        cache = args.cache_dir.expanduser().absolute()
        cargo = args.cargo or shutil.which("cargo")
        private_cargo = cache / "cargo/bin/cargo"
        private = not cargo and private_cargo.is_file()
        cargo = str(private_cargo) if private else cargo
        if not cargo:
            raise ValueError(f"Install Rust {manifest['rust_toolchain']} or pass --cargo PATH before building")
        destination = args.install_dir or Path.home() / ".local/share/qode/runtimes" / (
            manifest["version"] + "-qode." + str(manifest["branding_revision"]))
        destination = destination.expanduser().absolute()
        if (destination / "codex").resolve() == Path(shutil.which("codex") or "/nonexistent").resolve():
            raise ValueError("Choose a separate install directory, outside the standard Codex installation")
        cache.mkdir(parents=True, exist_ok=True)
        source = prepare_source(cache, manifest)
        environment = {**os.environ, "RUSTUP_TOOLCHAIN": manifest["rust_toolchain"],
                       "CARGO_BUILD_JOBS": str(args.jobs), "CARGO_PROFILE_RELEASE_LTO": "false",
                       "CARGO_PROFILE_RELEASE_DEBUG": "0", "CARGO_PROFILE_RELEASE_STRIP": "symbols",
                       "CARGO_PROFILE_RELEASE_CODEGEN_UNITS": "16"}
        if private:
            environment.update(CARGO_HOME=str(cache / "cargo"), RUSTUP_HOME=str(cache / "rustup"))
        environment["PATH"] = str(Path(cargo).absolute().parent) + os.pathsep + os.environ.get("PATH", os.defpath)
        compiler = run(["rustc", "--version"], env=environment, capture=True).decode().strip()
        if not compiler.startswith("rustc " + manifest["rust_toolchain"] + " "):
            raise ValueError("Rust compiler does not match the pinned toolchain: " + compiler)
        print(f"Building Qode branding revision {manifest['branding_revision']} on Codex {manifest['version']}", flush=True)
        run([cargo, "build", "--locked", "--release", "-p", "codex-cli", "--bin", "codex"],
            cwd=source / "codex-rs", env=environment)
        executable = install_binary(source, destination, manifest)
        print(f"Installed {executable}\nRun native integration tests before selecting it in Qode's config.json.")
        return 0
    except (OSError, ValueError, subprocess.CalledProcessError) as exc:
        print("Qode runtime build failed: " + str(exc), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
