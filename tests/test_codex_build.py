"""Branded runtime source verification without compilers or network access."""

import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from scripts import build_codex as build
from local_harness.runtime import PINNED_VERSION


class BrandedBuildTests(unittest.TestCase):
    def test_release_normalization_preserves_external_dependency_pins(self):
        original = b'''version = 4

[[package]]
name = "codex-cli"
version = "0.0.0"

[[package]]
name = "external-zero"
version = "0.0.0"
source = "registry+https://example.test/index"
checksum = "keep"
'''
        normalized = build.normalize_lockfile(original, "0.163.0")
        self.assertEqual(normalized, original.replace(b'version = "0.0.0"', b'version = "0.163.0"', 1))

    def test_source_patch_is_repeatable_and_rejects_unreviewed_changes(self):
        with tempfile.TemporaryDirectory() as directory:
            cache = Path(directory)
            source = cache / "codex-0.163.0"
            source.mkdir()
            def git(*arguments):
                return subprocess.check_output(["git", *arguments], cwd=source, stderr=subprocess.DEVNULL)
            git("init", "-q")
            git("remote", "add", "origin", "https://github.com/openai/codex.git")
            (source / "codex-rs").mkdir()
            original_lock = b'[[package]]\nname = "codex-cli"\nversion = "0.0.0"\n'
            (source / "codex-rs/Cargo.lock").write_bytes(original_lock)
            target = source / "header.txt"
            target.write_text("OpenAI Codex\n")
            git("add", ".")
            git("-c", "user.name=Fixture", "-c", "user.email=fixture@example.test", "commit", "-qm", "fixture")
            target.write_text("Qode\n")
            branding_patch = git("diff", "--", "header.txt")
            target.write_text("OpenAI Codex\n")
            patch_file = cache / "branding.patch"
            patch_file.write_bytes(branding_patch)
            manifest = {"version": "0.163.0", "upstream_ref": "unused",
                        "upstream_repo": "https://github.com/openai/codex.git",
                        "upstream_commit": git("rev-parse", "HEAD").decode().strip(),
                        "patches": [{"file": patch_file.name, "sha256": build.digest(branding_patch)}],
                        "upstream_lockfile_sha256": build.digest(original_lock),
                        "normalized_lockfile_sha256": build.digest(build.normalize_lockfile(original_lock, "0.163.0"))}
            with patch.object(build, "MANIFEST", cache / "manifest.json"):
                self.assertEqual(build.prepare_source(cache, manifest), source)
                self.assertEqual(target.read_text(), "Qode\n")
                self.assertEqual(build.prepare_source(cache, manifest), source)
                (source / "build.rs").write_text("unreviewed build script")
                with self.assertRaisesRegex(ValueError, "untracked files"):
                    build.prepare_source(cache, manifest)
                (source / "build.rs").unlink()
                target.write_text("unreviewed\n")
                with self.assertRaises((ValueError, subprocess.CalledProcessError)):
                    build.prepare_source(cache, manifest)
                target.write_text("Qode\n")
                (source / "codex-rs/Cargo.lock").write_bytes(original_lock + b"# unexpected dependency change\n")
                with self.assertRaisesRegex(ValueError, "unreviewed dependency"):
                    build.prepare_source(cache, manifest)
                patch_file.write_bytes(branding_patch + b"# tamper\n")
                with self.assertRaisesRegex(ValueError, "checksum"):
                    build.prepare_source(cache, manifest)

    def test_tracked_patch_and_manifest_agree(self):
        manifest = json.loads(build.MANIFEST.read_text())
        self.assertEqual(manifest["version"], PINNED_VERSION)
        for item in manifest["patches"]:
            self.assertEqual(build.digest((build.MANIFEST.parent / item["file"]).read_bytes()), item["sha256"])

    def test_install_is_separate_and_retains_provenance(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "source"
            binary = source / "codex-rs/target/release/codex"
            binary.parent.mkdir(parents=True)
            binary.write_text('#!/bin/sh\nprintf "codex-cli 0.163.0\\n"\n')
            binary.chmod(0o700)
            for name in ("LICENSE", "NOTICE"):
                (source / name).write_text(name)
            manifest = {"version": "0.163.0", "branding_revision": 1}
            destination = root / "runtime"
            executable = build.install_binary(source, destination, manifest)
            self.assertEqual(executable.read_bytes(), binary.read_bytes())
            provenance = json.loads((destination / "build.json").read_text())
            self.assertEqual(provenance["binary_sha256"], build.digest(binary.read_bytes()))
            self.assertEqual((destination / "NOTICE").read_text(), "NOTICE")
            foreign = root / "foreign"
            foreign.mkdir()
            (foreign / "codex").write_text("keep")
            with self.assertRaisesRegex(ValueError, "not owned"):
                build.install_binary(source, foreign, manifest)
            self.assertEqual((foreign / "codex").read_text(), "keep")
            linked = root / "linked"
            linked.mkdir()
            (linked / "codex").symlink_to(foreign / "codex")
            with self.assertRaisesRegex(ValueError, "symlink"):
                build.install_binary(source, linked, manifest)


if __name__ == "__main__":
    unittest.main()
