from __future__ import annotations

import json
import sys
import tempfile
import unittest
from datetime import UTC, datetime
from pathlib import Path
from unittest.mock import patch

SCRIPTS = __import__("pathlib").Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SCRIPTS))

import cleanup_private_plans as cleanup


class FakeVersionStore:
    def __init__(self, pages):
        self.pages = list(pages)
        self.calls = []
        self.deleted = []
        self.entries = []
        self.events = []

    def list_versions(self, prefix, key_marker, version_marker):
        self.calls.append((prefix, key_marker, version_marker))
        self.events.append("list")
        if self.pages:
            page = self.pages.pop(0)
            self.entries.extend(
                [*page.get("Versions", []), *page.get("DeleteMarkers", [])]
            )
            return page
        return {
            "Versions": [
                e
                for e in self.entries
                if (e["Key"], e["VersionId"]) not in self.deleted
            ],
            "IsTruncated": False,
        }

    def delete_version(self, key, version_id):
        self.events.append("delete")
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
            "plans/diagnostic-uploader-probe/123/prepare/terraform-plan-diagnostic.log"
        )
        cleanup.cleanup_exact_probe_version(store, key=key, version_id="probe-version")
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

    def test_consumed_prefix_is_exact_and_unconsumed_recent_versions_survive(self):
        prefix = "plans/release-p/123/prepare/"
        entries = [
            {
                "Key": prefix + "terraform.tfplan",
                "VersionId": "plan",
                "LastModified": "2026-12-03T11:59:00Z",
            },
            {
                "Key": prefix + "db-config-lambda.zip",
                "VersionId": "package",
                "LastModified": "2026-12-03T11:59:00Z",
            },
            {
                "Key": "plans/release-p/123/prepare-other/terraform.tfplan",
                "VersionId": "other",
                "LastModified": "2026-12-03T11:59:00Z",
            },
            {
                "Key": "releases/dev/active.json",
                "VersionId": "active",
                "LastModified": "2020-01-01T00:00:00Z",
            },
        ]
        store = FakeVersionStore([{"Versions": entries}])
        report = cleanup.cleanup_plan_versions(
            store,
            now=datetime(2026, 12, 3, 12, tzinfo=UTC),
            consumed_prefixes=[prefix],
        )
        self.assertEqual(report["deleted_versions"], 2)
        self.assertEqual(report["consumed_versions_deleted"], 2)
        self.assertEqual(report["overdue_versions_after"], 0)
        self.assertEqual(report["oldest_remaining_age_hours"], 0.017)
        self.assertNotIn("Key", json.dumps(report))
        self.assertNotIn("VersionId", json.dumps(report))
        self.assertEqual(
            set(store.deleted),
            {(entries[i]["Key"], entries[i]["VersionId"]) for i in (0, 1)},
        )

    def test_rejects_broad_consumed_prefixes_before_listing_or_deleting(self):
        for prefix in (
            "plans/",
            "releases/dev/",
            "plans/../123/prepare/",
            "plans/release/123/",
            "plans/release/123/prepare",
        ):
            store = FakeVersionStore([])
            with self.subTest(prefix=prefix), self.assertRaises(ValueError):
                cleanup.cleanup_plan_versions(
                    store, now=datetime.now(UTC), consumed_prefixes=[prefix]
                )
            self.assertEqual(store.calls, [])
            self.assertEqual(store.deleted, [])

    def test_lists_all_pages_before_deleting_any_continuation_marker(self):
        key = "plans/old/123/prepare/terraform.tfplan"
        store = FakeVersionStore(
            [
                {
                    "Versions": [
                        {
                            "Key": key,
                            "VersionId": "v1",
                            "LastModified": "2020-01-01T00:00:00Z",
                        }
                    ],
                    "IsTruncated": True,
                    "NextKeyMarker": key,
                    "NextVersionIdMarker": "v1",
                },
                {
                    "Versions": [
                        {
                            "Key": key,
                            "VersionId": "v2",
                            "LastModified": "2020-01-01T00:00:00Z",
                        }
                    ]
                },
            ]
        )
        report = cleanup.cleanup_plan_versions(store, now=datetime.now(UTC))
        self.assertEqual(store.events, ["list", "list", "delete", "delete", "list"])
        self.assertEqual(report["deleted_versions"], 2)

    def test_failed_post_delete_verification_is_reported_as_failure(self):
        entry = {
            "Key": "plans/old/123/prepare/terraform.tfplan",
            "VersionId": "v1",
            "LastModified": "2020-01-01T00:00:00Z",
        }
        store = FakeVersionStore([{"Versions": [entry]}, {"Versions": [entry]}])
        with tempfile.TemporaryDirectory() as temp:
            report = Path(temp) / "report.json"
            with (
                patch.object(sys, "argv", ["cleanup", "--report", str(report)]),
                patch.object(cleanup, "verify_cleanup_identity"),
                patch.object(cleanup, "AwsCliVersionStore", return_value=store),
            ):
                self.assertEqual(cleanup.main(), 1)
            content = json.loads(report.read_text())
            self.assertEqual(content["status"], "failed")
            self.assertNotIn("terraform.tfplan", report.read_text())

    def test_exact_probe_cleanup_fails_if_requested_version_still_exists(self):
        key = (
            "plans/diagnostic-uploader-probe/123/prepare/terraform-plan-diagnostic.log"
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

        removed = cleanup.cleanup_plan_versions(
            store, now=datetime(2026, 12, 3, 12, 0, tzinfo=UTC)
        )

        self.assertEqual(removed["deleted_versions"], 2)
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

        removed = cleanup.cleanup_plan_versions(
            store, now=datetime(2026, 12, 3, 12, 0, tzinfo=UTC)
        )

        self.assertEqual(removed["deleted_versions"], 0)
        self.assertEqual(store.calls[1][1:], ("plans/next", "marker"))
        self.assertEqual(store.deleted, [])


if __name__ == "__main__":
    unittest.main()
