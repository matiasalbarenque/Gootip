from __future__ import annotations

import sys
import unittest
from unittest.mock import patch

SCRIPTS = __import__("pathlib").Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SCRIPTS))

import validate_migrations


class ValidateMigrationsTests(unittest.TestCase):
    def setUp(self):
        self.candidate = {
            "commit_sha": "a" * 40,
            "services": {
                service: {
                    "artifacts": {
                        "migration": {"migration_manifest_sha256": "b" * 64}
                    }
                }
                for service in ("auth", "core")
            },
        }
        self.versions = {
            "auth": {"runner_version": "12"},
            "core": {"runner_version": "34"},
        }

    @patch("validate_migrations.invoke")
    def test_invokes_one_read_only_validation_per_service(self, invoke):
        invoke.side_effect = [
            {
                "operation": "validate",
                "commit_sha": "a" * 40,
                "status": "succeeded",
                "history_sha256": "c" * 64,
                "pending_ids": ["000003"],
                "run_id": "step9-auth-validate",
            },
            {
                "operation": "validate",
                "commit_sha": "a" * 40,
                "status": "succeeded",
                "history_sha256": "d" * 64,
                "pending_names": [],
                "run_id": "step9-core-validate",
            },
        ]

        results = validate_migrations.validate_candidate(
            self.candidate, self.versions, "step9"
        )

        self.assertEqual([call.args[0] for call in invoke.call_args_list], ["auth", "core"])
        self.assertTrue(all(call.args[1] == "validate" for call in invoke.call_args_list))
        self.assertEqual(results["auth"]["pending"], ["000003"])
        self.assertEqual(results["auth"]["evidence_type"], "validate_only")
        self.assertEqual(results["core"]["history_sha256"], "d" * 64)

    @patch("validate_migrations.invoke")
    def test_stops_on_first_failure_without_retry(self, invoke):
        invoke.side_effect = validate_migrations.MigrationError("auth: denied")
        with self.assertRaisesRegex(validate_migrations.MigrationError, "auth: denied"):
            validate_migrations.validate_candidate(
                self.candidate, self.versions, "step9"
            )
        invoke.assert_called_once()


if __name__ == "__main__":
    unittest.main()
