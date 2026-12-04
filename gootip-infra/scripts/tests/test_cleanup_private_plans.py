from __future__ import annotations

import sys
import unittest
from datetime import datetime, timezone

SCRIPTS = __import__("pathlib").Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SCRIPTS))

import cleanup_private_plans as cleanup


class FakeVersionStore:
    def __init__(self, pages):
        self.pages = list(pages)
        self.calls = []
        self.deleted = []

    def list_versions(self, prefix, key_marker, version_marker):
        self.calls.append((prefix, key_marker, version_marker))
        return self.pages.pop(0)

    def delete_version(self, key, version_id):
        self.deleted.append((key, version_id))


class CleanupPrivatePlansTests(unittest.TestCase):
    def test_exact_probe_cleanup_deletes_and_verifies_only_the_requested_version(self):
        store = FakeVersionStore(
            [
                {
                    "Versions": [
                        {
                            "Key": "plans/diagnostic-uploader-probe/123/prepare/terraform-plan-diagnostic.log",
                            "VersionId": "other-version",
                        }
                    ],
                    "DeleteMarkers": [],
                    "IsTruncated": False,
                }
            ]
        )
        key = (
            "plans/diagnostic-uploader-probe/123/prepare/"
            "terraform-plan-diagnostic.log"
        )
        cleanup.cleanup_exact_probe_version(
            store, key=key, version_id="probe-version"
        )
        self.assertEqual(store.deleted, [(key, "probe-version")])
        self.assertEqual(store.calls, [(key, None, None)])

    def test_exact_probe_cleanup_rejects_keys_outside_probe_prefix(self):
        store = FakeVersionStore([])
        with self.assertRaises(ValueError):
            cleanup.cleanup_exact_probe_version(
                store,
                key="plans/another-run/123/prepare/terraform-plan-diagnostic.log",
                version_id="probe-version",
            )
        self.assertEqual(store.deleted, [])

    def test_exact_probe_cleanup_fails_if_requested_version_still_exists(self):
        key = (
            "plans/diagnostic-uploader-probe/123/prepare/"
            "terraform-plan-diagnostic.log"
        )
        store = FakeVersionStore(
            [
                {
                    "Versions": [{"Key": key, "VersionId": "probe-version"}],
                    "DeleteMarkers": [],
                    "IsTruncated": False,
                }
            ]
        )
        with self.assertRaises(RuntimeError):
            cleanup.cleanup_exact_probe_version(
                store, key=key, version_id="probe-version"
            )
        self.assertEqual(store.deleted, [(key, "probe-version")])

    def test_cancelled_run_objects_expire_but_recent_and_release_objects_remain(self):
        store = FakeVersionStore(
            [
                {
                    "Versions": [
                        {
                            "Key": "plans/run/prepare/terraform.tfplan",
                            "VersionId": "old-plan",
                            "LastModified": "2026-12-02T11:59:59Z",
                        },
                        {
                            "Key": "plans/run/prepare/plan-record.json",
                            "VersionId": "recent-record",
                            "LastModified": "2026-12-03T11:59:59Z",
                        },
                        {
                            "Key": "releases/dev/active.json",
                            "VersionId": "active",
                            "LastModified": "2026-12-01T00:00:00Z",
                        },
                    ],
                    "DeleteMarkers": [
                        {
                            "Key": "plans/cancelled/activate/terraform.tfplan",
                            "VersionId": "old-marker",
                            "LastModified": "2026-12-02T00:00:00Z",
                        }
                    ],
                    "IsTruncated": False,
                }
            ]
        )

        removed = cleanup.cleanup_old_versions(
            store, now=datetime(2026, 12, 3, 12, 0, tzinfo=timezone.utc)
        )

        self.assertEqual(removed, 2)
        self.assertEqual(
            set(store.deleted),
            {
                ("plans/run/prepare/terraform.tfplan", "old-plan"),
                ("plans/cancelled/activate/terraform.tfplan", "old-marker"),
            },
        )
        self.assertEqual(store.calls[0][0], "plans/")

    def test_paginates_versions_and_never_deletes_outside_plan_prefix(self):
        store = FakeVersionStore(
            [
                {
                    "Versions": [],
                    "IsTruncated": True,
                    "NextKeyMarker": "plans/next",
                    "NextVersionIdMarker": "marker",
                },
                {
                    "Versions": [
                        {
                            "Key": "plans/../escape",
                            "VersionId": "bad",
                            "LastModified": "2020-01-01T00:00:00Z",
                        }
                    ],
                    "IsTruncated": False,
                },
            ]
        )

        removed = cleanup.cleanup_old_versions(
            store, now=datetime(2026, 12, 3, 12, 0, tzinfo=timezone.utc)
        )

        self.assertEqual(removed, 0)
        self.assertEqual(store.calls[1][1:], ("plans/next", "marker"))
        self.assertEqual(store.deleted, [])


if __name__ == "__main__":
    unittest.main()
