"""Reservation snapshots tolerate concurrent completion without losing uncertainty."""

import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from local_harness.inference_state import (
    InferenceReservation,
    InferenceUnresolved,
    _records,
    check_inference_recovery,
)


class InferenceRecordReadTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.directory = Path(temporary.name)

    def reservation(self, *, unknown=False):
        reservation = InferenceReservation(self.directory, "http://127.0.0.1:9/v1", "fixture").begin()
        if unknown:
            reservation.unknown("Controlled unconfirmed exchange")
        return reservation

    def assert_only_unknown_peer(self, records, peer):
        self.assertEqual(len(records), 1)
        self.assertEqual(records[0]["id"], peer.record["id"])
        self.assertEqual(records[0]["phase"], "unknown")
        self.assertEqual(records[0]["reason"], "Controlled unconfirmed exchange")
        self.assertTrue(records[0]["owner_alive"])
        self.assertNotIn("corrupt", records[0])

    def test_completion_after_enumeration_before_stat_preserves_other_unknown_record(self):
        completing, peer = self.reservation(), self.reservation(unknown=True)
        peer_before = peer.path.read_bytes()
        original_stat = Path.stat
        completed = False

        def stat(path, *args, **kwargs):
            nonlocal completed
            if path == completing.path and not completed:
                completed = True
                completing.complete()
            return original_stat(path, *args, **kwargs)

        with patch.object(Path, "stat", stat):
            records = _records(self.directory)
        self.assertTrue(completed)
        self.assert_only_unknown_peer(records, peer)
        self.assertEqual(peer.path.read_bytes(), peer_before)

    def test_completion_after_stat_before_read_preserves_other_unknown_record(self):
        completing, peer = self.reservation(), self.reservation(unknown=True)
        peer_before = peer.path.read_bytes()
        original_read = Path.read_text
        completed = False

        def read(path, *args, **kwargs):
            nonlocal completed
            if path == completing.path and not completed:
                completed = True
                completing.complete()
            return original_read(path, *args, **kwargs)

        with patch.object(Path, "read_text", read):
            records = _records(self.directory)
        self.assertTrue(completed)
        self.assert_only_unknown_peer(records, peer)
        self.assertEqual(peer.path.read_bytes(), peer_before)

    def test_remaining_active_owner_keeps_shared_and_exclusive_recovery_boundaries(self):
        completing, active = self.reservation(), self.reservation()
        original_read = Path.read_text

        def read(path, *args, **kwargs):
            if path == completing.path:
                completing.complete()
            return original_read(path, *args, **kwargs)

        with patch.object(Path, "read_text", read):
            check_inference_recovery(self.directory)
        self.assertEqual([row["id"] for row in _records(self.directory)], [active.record["id"]])
        with self.assertRaises(InferenceUnresolved):
            check_inference_recovery(self.directory, exclusive=True)

    def test_existing_unreadable_record_remains_unknown_and_blocks_recovery(self):
        reservation = self.reservation()
        before = reservation.path.read_bytes()
        original_read = Path.read_text

        def read(path, *args, **kwargs):
            if path == reservation.path:
                raise PermissionError("Controlled unreadable reservation")
            return original_read(path, *args, **kwargs)

        with patch.object(Path, "read_text", read):
            record = _records(self.directory)[0]
            self.assertTrue(record["corrupt"])
            self.assertEqual(record["phase"], "unknown")
            with self.assertRaises(InferenceUnresolved):
                check_inference_recovery(self.directory)
        self.assertEqual(reservation.path.read_bytes(), before)

    def test_existing_invalid_and_oversized_records_remain_unknown(self):
        reservation = self.reservation()
        contents = [b"{invalid", b"[]", b"\xff", json.dumps({"id": "other", "phase": "active"}).encode(),
                    json.dumps({"id": reservation.path.stem, "phase": "complete"}).encode(),
                    json.dumps(reservation.record).encode() + b" " * 16385]
        for content in contents:
            with self.subTest(content_prefix=content[:30]):
                reservation.path.write_bytes(content)
                record = _records(self.directory)[0]
                self.assertTrue(record["corrupt"])
                self.assertEqual(record["phase"], "unknown")
                self.assertFalse(record["owner_alive"])
                with self.assertRaises(InferenceUnresolved):
                    check_inference_recovery(self.directory)
                self.assertEqual(reservation.path.read_bytes(), content)

    def test_existing_dangling_symlink_is_not_treated_as_completed(self):
        reservation = self.reservation()
        reservation.complete()
        reservation.path.symlink_to(self.directory / "missing-target")
        record = _records(self.directory)[0]
        self.assertTrue(record["corrupt"])
        self.assertEqual(record["phase"], "unknown")
        self.assertTrue(reservation.path.is_symlink())

    def test_unconfirmed_absence_stays_unknown_when_entry_still_exists(self):
        reservation = self.reservation()
        before = reservation.path.read_bytes()
        original_read = Path.read_text

        def read(path, *args, **kwargs):
            if path == reservation.path:
                raise FileNotFoundError("Controlled read raced with replacement")
            return original_read(path, *args, **kwargs)

        with patch.object(Path, "read_text", read):
            record = _records(self.directory)[0]
        self.assertTrue(record["corrupt"])
        self.assertEqual(record["phase"], "unknown")
        self.assertEqual(reservation.path.read_bytes(), before)

    def test_failed_absence_recheck_keeps_the_unknown_record(self):
        reservation = self.reservation()
        original_read, original_lstat = Path.read_text, Path.lstat

        def read(path, *args, **kwargs):
            if path == reservation.path:
                raise FileNotFoundError("Controlled read raced with replacement")
            return original_read(path, *args, **kwargs)

        def lstat(path, *args, **kwargs):
            if path == reservation.path:
                raise PermissionError("Controlled absence check unavailable")
            return original_lstat(path, *args, **kwargs)

        with patch.object(Path, "read_text", read), patch.object(Path, "lstat", lstat):
            record = _records(self.directory)[0]
        self.assertTrue(record["corrupt"])
        self.assertEqual(record["phase"], "unknown")
        self.assertTrue(reservation.path.exists())


if __name__ == "__main__":
    unittest.main()
