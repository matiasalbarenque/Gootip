from __future__ import annotations

import sys
import unittest
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SCRIPTS))

import verify_migration_results as verify


class VerifyMigrationResultsTests(unittest.TestCase):
    def setUp(self):
        self.candidate = {"commit_sha": "a" * 40, "services": {}}
        self.results = {}
        for service in ("auth", "core"):
            manifest = service[0] * 64
            self.candidate["services"][service] = {
                "artifacts": {"migration": {"migration_manifest_sha256": manifest}}
            }
            pending = "pending_ids" if service == "auth" else "pending_names"
            self.results[service] = {
                "status": "verified",
                "runner_version": "4",
                "manifest_sha256": manifest,
                "history_sha256": "c" * 64,
                "pending": [],
                "operations": [
                    {
                        "operation": operation,
                        "commit_sha": "a" * 40,
                        "manifest_sha256": manifest,
                        "status": "succeeded" if index < 3 else "no_changes",
                        "error_code": None,
                        "history_sha256": "c" * 64,
                        pending: [],
                    }
                    for index, operation in enumerate(
                        ("validate", "apply", "validate", "apply")
                    )
                ],
            }

    def test_accepts_exact_candidate_migration_evidence(self):
        verify.verify_results(
            self.candidate, self.results, {"auth": "4", "core": "4"}
        )

    def test_accepts_read_only_validation_evidence_without_apply_operations(self):
        results = {
            service: {
                "evidence_type": "validate_only",
                "operation": "validate",
                "commit_sha": self.candidate["commit_sha"],
                "runner_version": "4",
                "manifest_sha256": self.candidate["services"][service]["artifacts"][
                    "migration"
                ]["migration_manifest_sha256"],
                "status": "succeeded",
                "history_sha256": "c" * 64,
                "pending": [],
                "run_id": f"spec11-step9-47442098847-{service}-validate",
            }
            for service in ("auth", "core")
        }
        verify.verify_results(
            self.candidate, results, {"auth": "4", "core": "4"}
        )

        pending = {**results, "auth": {**results["auth"], "pending": ["000003"]}}
        with self.assertRaisesRegex(ValueError, "read-only validation"):
            verify.verify_results(self.candidate, pending, {"auth": "4", "core": "4"})

    def test_rejects_wrong_manifest_runner_or_pending_work(self):
        altered = {**self.results, "auth": {**self.results["auth"], "manifest_sha256": "d" * 64}}
        with self.assertRaisesRegex(ValueError, "incomplete or mismatched"):
            verify.verify_results(self.candidate, altered, {"auth": "4", "core": "4"})
        altered = {**self.results, "core": {**self.results["core"], "runner_version": "3"}}
        with self.assertRaisesRegex(ValueError, "incomplete or mismatched"):
            verify.verify_results(self.candidate, altered, {"auth": "4", "core": "4"})
        altered = {**self.results, "auth": {**self.results["auth"], "pending": ["m001"]}}
        with self.assertRaisesRegex(ValueError, "incomplete or mismatched"):
            verify.verify_results(self.candidate, altered, {"auth": "4", "core": "4"})

    def test_rejects_operation_identity_and_history_changes(self):
        auth = self.results["auth"]
        altered_op = dict(auth["operations"][0], commit_sha="b" * 40)
        altered = {
            **self.results,
            "auth": {**auth, "operations": [altered_op, *auth["operations"][1:]]},
        }
        with self.assertRaisesRegex(ValueError, "operation evidence"):
            verify.verify_results(self.candidate, altered, {"auth": "4", "core": "4"})
        altered_last = dict(auth["operations"][-1], history_sha256="d" * 64)
        altered = {
            **self.results,
            "auth": {
                **auth,
                "operations": [*auth["operations"][:-1], altered_last],
            },
        }
        with self.assertRaisesRegex(ValueError, "history"):
            verify.verify_results(self.candidate, altered, {"auth": "4", "core": "4"})


if __name__ == "__main__":
    unittest.main()
