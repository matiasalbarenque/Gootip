from __future__ import annotations

import hashlib
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock

SCRIPTS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SCRIPTS))
sys.path.insert(0, str(SCRIPTS / "tests"))

import promote_active_release as promotion
import verify_release_artifacts as verifier
from test_publish_release_artifacts import make_candidate


class PromoteActiveReleaseTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        root = Path(self.temp.name)
        self.baseline_path = root / "baseline.json"
        self.baseline_path.write_text('{"record_type":"adopted_baseline"}\n')
        self.baseline_sha = hashlib.sha256(self.baseline_path.read_bytes()).hexdigest()
        self.candidate = make_candidate(root, "a" * 40, "101")
        self.candidate.update(
            aws_account_id=promotion.ACCOUNT_ID,
            adopted_baseline_sha256=self.baseline_sha,
            previous_active_record_etag=None,
            api_origin="https://example.execute-api.us-east-2.amazonaws.com",
        )
        for service, details in self.candidate["services"].items():
            details["function_version"] = "1"
            migration_artifact = details["artifacts"]["migration"]
            manifest_name = (
                "migrations/manifest.json"
                if service == "auth"
                else "dist/migrations/manifest.json"
            )
            with zipfile.ZipFile(
                root / f"gootip-{service}" / "migration-lambda.zip"
            ) as archive:
                migration_artifact["migration_manifest_sha256"] = hashlib.sha256(
                    archive.read(manifest_name)
                ).hexdigest()
            for artifact in details["artifacts"].values():
                artifact["s3_version_id"] = f"{service}-version"
        self.candidate["layer"]["s3_version_id"] = "layer-version"
        self.migrations = {
            service: {
                "status": "verified",
                "runner_version": "4",
                "manifest_sha256": details["artifacts"]["migration"][
                    "migration_manifest_sha256"
                ],
                "history_sha256": "c" * 64,
                "pending": [],
            }
            for service, details in self.candidate["services"].items()
        }
        self.smoke = {
            "all_passed": True,
            "requests_sent": 5,
            "origin": self.candidate["api_origin"],
            "authorization_header_on_protected_probe": False,
            "checked_at_utc": "2026-12-03T18:00:52Z",
            "results": [{"status": status} for status in (200, 200, 200, 200, 401)],
        }
        self.args = {
            "candidate_key": f"releases/dev/candidates/{'a' * 40}/101/{'d' * 64}.json",
            "candidate_version": "candidate-v1",
            "candidate_sha256": "d" * 64,
            "activation_plan_sha256": "e" * 64,
            "migration_results": self.migrations,
            "smoke_report": self.smoke,
            "auth_runner_version": "4",
            "core_runner_version": "4",
            "workflow_run_id": "456",
            "workflow_run_url": "https://github.com/example/Gootip/actions/runs/456",
            "baseline_sha256": self.baseline_sha,
            "alias_versions": {"auth": "1", "core": "1"},
        }

    def build(self, **overrides):
        args = {**self.args, **overrides}
        return promotion.build_active_record(self.candidate, **args)

    def test_record_requires_successful_activation_evidence_and_preserves_baseline(
        self,
    ):
        active = self.build()
        active_path = Path(self.temp.name) / "active.json"
        active_path.write_text(__import__("json").dumps(active))
        self.assertEqual(
            verifier.load_active_release(active_path)["record_type"], "active_release"
        )

        self.assertEqual(active["record_type"], "active_release")
        self.assertEqual(active["services"]["auth"]["function_version"], "1")
        self.assertEqual(active["services"]["core"]["function_version"], "1")
        self.assertEqual(active["candidate_record"]["version_id"], "candidate-v1")
        self.assertEqual(
            active["activation_evidence"]["adopted_baseline_sha256"],
            self.baseline_sha,
        )

    def test_failed_migration_or_smoke_blocks_promotion(self):
        bad_migrations = {
            **self.migrations,
            "core": {**self.migrations["core"], "status": "failed"},
        }
        with self.assertRaisesRegex(promotion.PromotionError, "migration evidence"):
            self.build(migration_results=bad_migrations)
        with self.assertRaisesRegex(promotion.PromotionError, "five bounded"):
            self.build(smoke_report={**self.smoke, "all_passed": False})

    def test_failed_migration_recovery_never_writes_active_pointer(self):
        root = Path(self.temp.name)
        baseline = {
            "record_type": "adopted_baseline",
            "aws_account_id": promotion.ACCOUNT_ID,
            "region": promotion.REGION,
        }
        self.baseline_path.write_text(__import__("json").dumps(baseline))
        self.baseline_sha = hashlib.sha256(self.baseline_path.read_bytes()).hexdigest()
        self.candidate["adopted_baseline_sha256"] = self.baseline_sha
        candidate_path = root / "candidate.json"
        candidate_path.write_text(__import__("json").dumps(self.candidate))
        candidate_sha = promotion.sha256_file(candidate_path)
        migrations = {
            **self.migrations,
            "core": {**self.migrations["core"], "status": "failed"},
        }
        migration_path = root / "migrations.json"
        migration_path.write_text(__import__("json").dumps(migrations))
        smoke_path = root / "smoke.json"
        smoke_path.write_text(__import__("json").dumps(self.smoke))
        output_path = root / "promotion-result.json"
        candidate_key = (
            f"releases/dev/candidates/{self.candidate['commit_sha']}/"
            f"{self.candidate['workflow_run_id']}/{candidate_sha}.json"
        )
        argv = [
            "promote_active_release.py",
            "--candidate",
            str(candidate_path),
            "--candidate-key",
            candidate_key,
            "--candidate-version",
            "candidate-v1",
            "--candidate-sha256",
            candidate_sha,
            "--activation-plan-sha256",
            "e" * 64,
            "--migration-results",
            str(migration_path),
            "--smoke-report",
            str(smoke_path),
            "--auth-runner-version",
            "4",
            "--core-runner-version",
            "4",
            "--baseline",
            str(self.baseline_path),
            "--workflow-run-id",
            "456",
            "--workflow-run-url",
            "https://github.com/example/Gootip/actions/runs/456",
            "--output",
            str(output_path),
        ]

        with (
            mock.patch.object(sys, "argv", argv),
            mock.patch.object(promotion, "verify_deployment_identity"),
            mock.patch.object(promotion, "verified_alias_version", return_value="1"),
            mock.patch.object(promotion, "put_active_pointer") as put_pointer,
        ):
            self.assertEqual(promotion.main(), 1)

        put_pointer.assert_not_called()
        self.assertFalse(output_path.exists())

        # A failed smoke must block the real CLI writer too, even with clean migrations.
        migration_path.write_text(__import__("json").dumps(self.migrations))
        smoke_path.write_text(
            __import__("json").dumps({**self.smoke, "all_passed": False})
        )
        with (
            mock.patch.object(sys, "argv", argv),
            mock.patch.object(promotion, "verify_deployment_identity"),
            mock.patch.object(promotion, "verified_alias_version", return_value="1"),
            mock.patch.object(promotion, "put_active_pointer") as smoke_put,
        ):
            self.assertEqual(promotion.main(), 1)
        smoke_put.assert_not_called()
        self.assertFalse(output_path.exists())

    def test_missing_exact_object_versions_blocks_promotion(self):
        self.candidate["services"]["auth"]["artifacts"]["migration"][
            "s3_version_id"
        ] = "null"
        with self.assertRaisesRegex(promotion.PromotionError, "not version-pinned"):
            self.build()

    def test_invalid_plan_or_candidate_identity_blocks_promotion(self):
        with self.assertRaisesRegex(promotion.PromotionError, "identity"):
            self.build(activation_plan_sha256="bad")
        with self.assertRaisesRegex(promotion.PromotionError, "identity"):
            self.build(candidate_version="null")

    def test_clean_read_only_validation_is_accepted_and_mismatches_are_blocked(self):
        for service, item in self.migrations.items():
            item.update(
                evidence_type="validate_only",
                operation="validate",
                status="succeeded",
                commit_sha=self.candidate["commit_sha"],
                run_id=f"step10-{service}-validate",
            )
        self.assertEqual(self.build()["record_type"], "active_release")
        self.migrations["auth"]["pending"] = ["unexpected-migration"]
        with self.assertRaisesRegex(promotion.PromotionError, "read-only migration"):
            self.build()

    def test_authenticated_smoke_must_cover_every_required_operation(self):
        smoke = {
            "origin": self.candidate["api_origin"],
            **dict.fromkeys(
                [
                    "all_passed",
                    "auth_database_verified",
                    "authorized_core_write_verified",
                    "disposable_product_archived",
                    "unauthorized_write_denied",
                    "session_revoked",
                ],
                True,
            ),
        }
        self.assertIn(
            "authenticated_smoke_report_sha256",
            self.build(authenticated_smoke_report=smoke)["activation_evidence"],
        )
        for key in smoke:
            with self.subTest(key=key), self.assertRaises(promotion.PromotionError):
                self.build(
                    authenticated_smoke_report={
                        k: v for k, v in smoke.items() if k != key
                    }
                )

    def test_conditional_write_is_read_back_and_never_retried_on_mismatch(self):
        record = {"record_type": "active_release"}
        payload = (
            __import__("json").dumps(record, indent=2, sort_keys=True) + "\n"
        ).encode()
        calls = []

        def response(args):
            calls.append(args)
            if args[1] == "put-object":
                self.assertIn("--if-none-match", args)
                return {"VersionId": "new-version"}
            Path(args[-1]).write_bytes(payload)
            return {"VersionId": "new-version", "ServerSideEncryption": "AES256"}

        with mock.patch.object(promotion, "aws_json", side_effect=response):
            result = promotion.put_active_pointer(record, None)
        self.assertEqual(result["sha256"], hashlib.sha256(payload).hexdigest())
        self.assertEqual(len(calls), 2)
        with (
            mock.patch.object(
                promotion,
                "aws_json",
                side_effect=[{"VersionId": "v1"}, {"VersionId": "other"}],
            ) as aws,
            self.assertRaisesRegex(promotion.PromotionError, "read-back"),
        ):
            promotion.put_active_pointer(record, '"previous-etag"')
        self.assertEqual(aws.call_count, 2)

    def test_aws_error_reports_operation_and_code_without_private_stderr(self):
        result = mock.Mock(
            returncode=254,
            stderr="An error occurred (AccessDenied) private diagnostic",
            stdout="",
        )
        with (
            mock.patch.object(promotion.subprocess, "run", return_value=result),
            self.assertRaisesRegex(
                promotion.PromotionError, "s3api put-object failed: AccessDenied"
            ) as error,
        ):
            promotion.aws_json(["s3api", "put-object"])
        self.assertNotIn("private diagnostic", str(error.exception))


if __name__ == "__main__":
    unittest.main()
