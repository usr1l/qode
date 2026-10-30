"""Text-edit validation never changes files or expands native write authority."""

import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from local_harness.edit_policy import MAX_EDIT_FILES, MAX_PATCH_CHARS, validate_patch


def native_patch(*lines):
    return "\n".join(("*** Begin Patch", *lines, "*** End Patch")) + "\n"


class EditPolicyTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.workspace = self.root / "workspace"
        self.workspace.mkdir()

    def test_relative_unicode_create_update_move_and_delete_are_normalized_only(self):
        source = self.workspace / "資料.py"
        source.write_text("print('before')\n", encoding="utf-8")
        deleted = self.workspace / "old.txt"
        deleted.write_text("old\n")
        value = native_patch("*** Update File: 資料.py", "*** Move to: renamed.py", "@@",
                             "-print('before')", "+print('after')", "*** Delete File: old.txt",
                             "*** Add File: nested/new.txt", "+*** Delete File: this is plain text")
        result = validate_patch(value, self.workspace)
        self.assertIn("*** Update File: " + str(source), result)
        self.assertIn("*** Move to: " + str(self.workspace / "renamed.py"), result)
        self.assertIn("*** Add File: " + str(self.workspace / "nested/new.txt"), result)
        self.assertIn("+*** Delete File: this is plain text", result)
        self.assertEqual(source.read_text(), "print('before')\n")
        self.assertEqual(deleted.read_text(), "old\n")
        self.assertFalse((self.workspace / "nested").exists())
        self.assertFalse((self.workspace / "renamed.py").exists())

    def test_resolved_outside_paths_are_visible_to_native_permission_checks(self):
        outside = self.root / "outside.txt"
        outside.write_text("old\n")
        (self.workspace / "link.txt").symlink_to(outside)
        request = native_patch("*** Update File: link.txt", "@@", "-old", "+new")
        result = validate_patch(request, self.workspace)
        self.assertIn("*** Update File: " + str(outside), result)
        self.assertNotIn("link.txt", result)
        self.assertEqual(outside.read_text(), "old\n")

    def test_binary_office_nonregular_hardlink_and_large_sources_are_rejected(self):
        for name, contents in (("null.txt", b"a\x00b"), ("latin1.txt", b"\xff"),
                               ("office.docx", b"plain text"), ("page.pdf", b"%PDF-ASCII"),
                               ("huge.txt", b"x" * (128 * 1024 + 1))):
            with self.subTest(name=name):
                path = self.workspace / name
                path.write_bytes(contents)
                with self.assertRaises(ValueError):
                    validate_patch(native_patch("*** Delete File: " + name), self.workspace)
                self.assertEqual(path.read_bytes(), contents)
        regular = self.workspace / "regular.txt"
        regular.write_text("linked\n")
        os.link(regular, self.workspace / "hard.txt")
        with self.assertRaisesRegex(ValueError, "hard-linked"):
            validate_patch(native_patch("*** Delete File: hard.txt"), self.workspace)
        fifo = self.workspace / "pipe"
        os.mkfifo(fifo)
        with self.assertRaisesRegex(ValueError, "regular"):
            validate_patch(native_patch("*** Delete File: pipe"), self.workspace)
        with self.assertRaises((OSError, ValueError)):
            validate_patch(native_patch("*** Delete File: ."), self.workspace)

    def test_patch_limits_collisions_and_missing_workspace_fail_before_effects(self):
        existing = self.workspace / "existing.txt"
        existing.write_text("old\n")
        for value in (
            native_patch("*** Add File: existing.txt", "+overwrite"),
            native_patch("*** Update File: existing.txt", "*** Move to: existing.txt", "@@", "-old", "+new"),
            native_patch("*** Delete File: existing.txt", "*** Delete File: existing.txt"),
            native_patch("*** Add File: new.txt", "+" + "x" * MAX_PATCH_CHARS),
            native_patch(*[line for i in range(MAX_EDIT_FILES + 1)
                           for line in (f"*** Add File: file{i}.txt", "+text")]),
            native_patch("*** Add File: new.txt", "+text", "*** Begin Patch"),
        ):
            with self.subTest(value=value[:100]):
                with self.assertRaises(ValueError):
                    validate_patch(value, self.workspace)
                self.assertEqual(existing.read_text(), "old\n")
                self.assertFalse((self.workspace / "new.txt").exists())
        with self.assertRaisesRegex(ValueError, "Choose a workspace"):
            validate_patch(native_patch("*** Add File: new.txt", "+text"), None)
        for name in ("a.txt", "b.txt"):
            (self.workspace / name).write_text("x" * 70000)
        with self.assertRaisesRegex(ValueError, "128 KiB"):
            validate_patch(native_patch("*** Delete File: a.txt", "*** Delete File: b.txt"), self.workspace)

    def test_mounted_windows_paths_and_unavailable_drives(self):
        mount = Path("/mnt/c/Users/Public")
        if mount.is_dir() and os.access(mount, os.W_OK):
            with tempfile.TemporaryDirectory(prefix="qode-edit-fixture-", dir=mount) as directory:
                source = Path(directory) / "Unicode 漢.txt"
                source.write_text("before\n", encoding="utf-8")
                windows_path = "C:\\" + str(source.relative_to("/mnt/c")).replace("/", "\\")
                result = validate_patch(native_patch("*** Update File: " + windows_path,
                                                    "@@", "-before", "+after"), self.workspace)
                self.assertIn("*** Update File: " + str(source), result)
                self.assertEqual(source.read_text(), "before\n")
        with patch.object(Path, "is_dir", autospec=True, side_effect=lambda p: str(p) != "/mnt/z"):
            with self.assertRaisesRegex(ValueError, "not mounted"):
                validate_patch(native_patch("*** Add File: Z:\\new.txt", "+text"), self.workspace)

    def test_owned_runtime_state_is_protected_through_symlink_aliases(self):
        state = self.root / "state"
        state.mkdir()
        source = state / "config.toml"
        source.write_text("original\n")
        (self.workspace / "state-link").symlink_to(state, target_is_directory=True)
        for value in (native_patch("*** Delete File: " + str(source)),
                      native_patch("*** Add File: state-link/new.json", "+{}")):
            with self.assertRaisesRegex(ValueError, "Application-owned runtime state"):
                validate_patch(value, self.workspace, protected_root=state)
        self.assertEqual(source.read_text(), "original\n")
        self.assertFalse((state / "new.json").exists())

    def test_indented_operation_headers_cannot_escape_guard_validation(self):
        state = self.root / "state"
        state.mkdir()
        protected = state / "protected.json"
        protected.write_text("preserve\n")
        for whitespace in (" ", "\t", "\u00a0", "\u2003"):
            with self.subTest(whitespace=repr(whitespace)):
                value = native_patch("*** Add File: harmless.txt", "+content",
                                     whitespace + "*** Delete File: " + str(protected))
                with self.assertRaisesRegex(ValueError, "markers"):
                    validate_patch(value, self.workspace, protected_root=state)
                self.assertEqual(protected.read_text(), "preserve\n")
        for line in ("unprefixed content", "", "@@", "-removed"):
            with self.subTest(line=line):
                with self.assertRaises(ValueError):
                    validate_patch(native_patch("*** Add File: new.txt", line), self.workspace)
        existing = self.workspace / "context.txt"
        existing.write_text("first\nsecond\n")
        valid = native_patch("*** Update File: context.txt", "@@", " first", "-second", "+changed")
        self.assertIn(" first\n", validate_patch(valid, self.workspace))

    def test_serving_application_is_protected_from_automatic_code_reload(self):
        application = self.root / "serving-app"
        application.mkdir()
        backend = application / "server.py"
        backend.write_text("original\n")
        (self.workspace / "app-link").symlink_to(application, target_is_directory=True)
        for value in (native_patch("*** Delete File: " + str(backend)),
                      native_patch("*** Add File: app-link/ui/script.js", "+untrusted()")):
            with self.assertRaisesRegex(ValueError, "running application's files"):
                validate_patch(value, self.workspace, application_root=application)
        self.assertEqual(backend.read_text(), "original\n")


if __name__ == "__main__":
    unittest.main()
