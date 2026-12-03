from __future__ import annotations

import hashlib
import zipfile
import sys
import tempfile
import unittest
from pathlib import Path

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
        self.args = dict(
            candidate_key=f"releases/dev/candidates/{'a' * 40}/101/{'d' * 64}.json",
            candidate_version="candidate-v1",
            candidate_sha256="d" * 64,
            activation_plan_sha256="e" * 64,
            migration_results=self.migrations,
            smoke_report=self.smoke,
            auth_runner_version="4",
            core_runner_version="4",
            workflow_run_id="456",
            workflow_run_url="https://github.com/example/Gootip/actions/runs/456",
            baseline_sha256=self.baseline_sha,
            alias_versions={"auth": "1", "core": "1"},
        )

    def build(self, **overrides):
        args = {**self.args, **overrides}
        return promotion.build_active_record(self.candidate, **args)

    def test_record_requires_successful_activation_evidence_and_preserves_baseline(self):
        active = self.build()
        active_path = Path(self.temp.name) / "active.json"
        active_path.write_text(__import__("json").dumps(active))
        self.assertEqual(verifier.load_active_release(active_path)["record_type"], "active_release")

        self.assertEqual(active["record_type"], "active_release")
        self.assertEqual(active["services"]["auth"]["function_version"], "1")
        self.assertEqual(active["services"]["core"]["function_version"], "1")
        self.assertEqual(active["candidate_record"]["version_id"], "candidate-v1")
        self.assertEqual(
            active["activation_evidence"]["adopted_baseline_sha256"],
            self.baseline_sha,
        )

    def test_failed_migration_or_smoke_blocks_promotion(self):
        bad_migrations = {**self.migrations, "core": {**self.migrations["core"], "status": "failed"}}
        with self.assertRaisesRegex(promotion.PromotionError, "migration evidence"):
            self.build(migration_results=bad_migrations)
        with self.assertRaisesRegex(promotion.PromotionError, "five bounded"):
            self.build(smoke_report={**self.smoke, "all_passed": False})

    def test_missing_exact_object_versions_blocks_promotion(self):
        self.candidate["services"]["auth"]["artifacts"]["migration"]["s3_version_id"] = "null"
        with self.assertRaisesRegex(promotion.PromotionError, "not version-pinned"):
            self.build()

    def test_invalid_plan_or_candidate_identity_blocks_promotion(self):
        with self.assertRaisesRegex(promotion.PromotionError, "identity"):
            self.build(activation_plan_sha256="bad")
        with self.assertRaisesRegex(promotion.PromotionError, "identity"):
            self.build(candidate_version="null")


if __name__ == "__main__":
    unittest.main()
