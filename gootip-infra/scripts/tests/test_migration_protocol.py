from __future__ import annotations

import sys
import unittest

SCRIPTS = __import__("pathlib").Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SCRIPTS))

import migration_protocol as protocol


def result(service="auth", operation="validate", **overrides):
    pending_field = "pending_ids" if service == "auth" else "pending_names"
    applied_field = "applied_ids" if service == "auth" else "applied_names"
    response = {
        "operation": operation,
        "run_id": "release-123-auth-validate",
        "commit_sha": "a" * 40,
        "status": "succeeded",
        "manifest_sha256": "b" * 64,
        "history_sha256": "c" * 64,
        "error_code": None,
        pending_field: [],
        applied_field: [],
    }
    response.update(overrides)
    return response


class MigrationProtocolTests(unittest.TestCase):
    def test_accepts_exact_runner_execution_and_history(self):
        accepted = protocol.validate_invoke(
            "auth",
            "validate",
            "release-123-auth-validate",
            "a" * 40,
            "b" * 64,
            "4",
            {"StatusCode": 200, "ExecutedVersion": "4"},
            result(),
        )
        self.assertEqual(accepted["history_sha256"], "c" * 64)

    def test_wrong_function_error_or_executed_version_blocks_activation(self):
        for metadata in (
            {"StatusCode": 200, "ExecutedVersion": "4", "FunctionError": "Unhandled"},
            {"StatusCode": 200, "ExecutedVersion": "3"},
            {"StatusCode": 500, "ExecutedVersion": "4"},
        ):
            with self.subTest(metadata=metadata), self.assertRaisesRegex(
                protocol.MigrationError, "status or executed version"
            ):
                protocol.validate_invoke(
                    "auth",
                    "validate",
                    "release-123-auth-validate",
                    "a" * 40,
                    "b" * 64,
                    "4",
                    metadata,
                    result(),
                )

    def test_wrong_artifact_or_response_identity_is_rejected(self):
        for field, value in (
            ("commit_sha", "d" * 40),
            ("manifest_sha256", "e" * 64),
            ("run_id", "another-run"),
            ("error_code", "history_mismatch"),
        ):
            with self.subTest(field=field), self.assertRaisesRegex(
                protocol.MigrationError, "identity or status"
            ):
                protocol.validate_invoke(
                    "core",
                    "validate",
                    "release-123-auth-validate",
                    "a" * 40,
                    "b" * 64,
                    "4",
                    {"StatusCode": 200, "ExecutedVersion": "4"},
                    result("core", **{field: value}),
                )

    def test_apply_with_pending_migrations_is_rejected(self):
        with self.assertRaisesRegex(protocol.MigrationError, "pending migrations"):
            protocol.validate_invoke(
                "core",
                "apply",
                "release-123-auth-validate",
                "a" * 40,
                "b" * 64,
                "4",
                {"StatusCode": 200, "ExecutedVersion": "4"},
                result("core", "apply", pending_names=["migration"]),
            )

    def test_history_must_match_after_apply_wait(self):
        with self.assertRaisesRegex(protocol.MigrationError, "history changed"):
            protocol.validate_invoke(
                "auth",
                "validate",
                "release-123-auth-validate",
                "a" * 40,
                "b" * 64,
                "4",
                {"StatusCode": 200, "ExecutedVersion": "4"},
                result(history_sha256="d" * 64),
                expected_history_sha256="c" * 64,
            )


if __name__ == "__main__":
    unittest.main()
