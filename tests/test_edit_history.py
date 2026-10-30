"""Native file changes restore as display data without opening their paths."""

import json
import unittest
from unittest.mock import patch

from local_harness.conversations import thread_file_activity, thread_messages
from local_harness.edit_policy import MAX_EDIT_DIFF_CHARS


def native_edit(identifier="edit-1", status="completed", changes=None):
    return {"id": identifier, "type": "fileChange", "status": status, "changes": changes or [
        {"path": "/fixture/<script>.py", "kind": {"type": "update", "move_path": "/other/new.py"},
         "diff": "-old\n+<script>display only</script>"},
        {"path": "/fixture/new.txt", "kind": {"type": "add"}, "diff": "+new"},
        {"path": "/fixture/old.txt", "kind": {"type": "delete"}, "diff": "-old"},
    ]}


class EditHistoryTests(unittest.TestCase):
    def test_native_edits_and_existing_file_jobs_restore_without_source_access(self):
        def file_job(tool, value):
            return {"type": "mcpToolCall", "server": "qode_files", "tool": tool,
                    "result": {"content": [{"type": "text", "text": json.dumps(value)}]}}

        edit = native_edit("shared-id")
        thread = {"turns": [{"items": [
            {"type": "userMessage", "content": [{"type": "text", "text": "Edit the file"}]},
            file_job("read_file", {"handle": "shared-id", "status": "pending"}),
            edit,
            file_job("collect_file_result", {"handle": "shared-id", "status": "completed", "result": {"path": "/fixture/source.txt"}}),
            {"type": "agentMessage", "text": "Updated."},
        ]}]}
        with patch("builtins.open", side_effect=AssertionError("History must not open source files")), \
                patch("os.open", side_effect=AssertionError("History must not open source files")):
            activity = thread_file_activity(thread)
            messages = thread_messages(thread)
        self.assertEqual(len(activity), 2)
        self.assertEqual(activity[0]["tool"], "read_file")
        self.assertEqual(activity[0]["status"], "completed")
        self.assertEqual(activity[1], {"handle": "shared-id", "tool": "apply_patch", "status": "completed",
                                       "result": {"changes": edit["changes"]}})
        self.assertEqual([message["text"] for message in messages], ["Edit the file", "Updated."])

    def test_edit_statuses_are_preserved_and_invalid_details_are_explicit(self):
        invalid = native_edit("oversized", changes=[{"path": "/fixture/file.txt", "kind": {"type": "update"}, "diff": "x" * (MAX_EDIT_DIFF_CHARS + 1)}])
        thread = {"turns": [{"items": [native_edit(status, status) for status in ("inProgress", "completed", "failed", "declined")] + [invalid]}]}
        activity = thread_file_activity(thread)
        self.assertEqual([job["status"] for job in activity[:4]], ["inProgress", "completed", "failed", "declined"])
        self.assertEqual(activity[4]["status"], "display unavailable")
        self.assertIn("review limit", activity[4]["error"])
        self.assertLessEqual(len(activity[4]["error"]), 500)
        self.assertNotIn("result", activity[4])

    def test_restored_edit_activity_keeps_the_existing_history_bound(self):
        thread = {"turns": [{"items": [native_edit("edit-" + str(index)) for index in range(35)]}]}
        activity = thread_file_activity(thread)
        self.assertEqual(len(activity), 32)
        self.assertEqual(activity[0]["handle"], "edit-3")
        self.assertEqual(activity[-1]["handle"], "edit-34")


if __name__ == "__main__":
    unittest.main()
