from __future__ import annotations

import base64
import contextlib
import hashlib
import io
import json
import sys
import tempfile
import unittest
from argparse import Namespace
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SCRIPTS))

import deployment_plan_review as review


class DeploymentPlanReviewTests(unittest.TestCase):
    def test_summary_counts_actions_and_flags_sensitive_destructive_changes(self):
        plan = {
            "resource_changes": [
                {"change": {"actions": ["create"]}},
                {"change": {"actions": ["update"]}},
                {"change": {"actions": ["delete"]}},
                {"change": {"actions": ["delete", "create"]}},
                {
                    "change": {
                        "actions": ["update"],
                        "before": {"environment": {"token": "old-private-value"}},
                        "after": {"environment": {"token": "new-private-value"}},
                        "before_sensitive": {"environment": {"token": True}},
                        "after_sensitive": {"environment": {"token": True}},
                    }
                },
            ]
        }

        result = review.summarize_plan(plan)

        self.assertEqual(
            result,
            {
                "counts": {"create": 1, "update": 2, "delete": 1, "replace": 1},
                "sensitive_changes": True,
                "destructive_changes": True,
            },
        )

    def test_public_summary_does_not_contain_resource_addresses_or_values(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            plan_file = root / "plan.tfplan"
            plan_file.write_bytes(b"opaque saved plan")
            plan_json = root / "plan.json"
            plan_json.write_text(
                json.dumps(
                    {
                        "resource_changes": [
                            {
                                "address": "aws_secretsmanager_secret_version.private",
                                "change": {
                                    "actions": ["update"],
                                    "before": {"secret": "old-secret-value"},
                                    "after": {"secret": "new-secret-value"},
                                    "before_sensitive": {"secret": True},
                                    "after_sensitive": {"secret": True},
                                },
                            },
                            {
                                "address": "aws_lambda_function.gootip_db_config[0]",
                                "change": {
                                    "actions": ["no-op"],
                                    "after": {
                                        "source_code_hash": base64.b64encode(
                                            hashlib.sha256(b"db package").digest()
                                        ).decode()
                                    },
                                },
                            },
                        ]
                    }
                )
            )
            args = Namespace(
                plan_id="run-123",
                phase="adoption",
                commit_sha="a" * 40,
                account_id="254234664925",
                region="us-east-2",
                terraform_version="1.17.1",
                provider_lock_sha256="b" * 64,
                configuration_sha256="c" * 64,
                plan_object_key="plans/run-123/plan.tfplan",
                plan_object_version="plan-object-version",
                plan_json_object_key="plans/run-123/plan.json",
                plan_json_object_version="json-object-version",
                created_at="2026-12-03T12:00:00Z",
                expires_at="2026-12-04T00:00:00Z",
                state_lineage="lineage-123",
                state_serial=7,
                state_object_version="state-version-1",
                plan_file=plan_file,
                plan_json=plan_json,
                release_manifest_sha256=None,
                artifact_sha256=None,
                db_config_artifact_key="plans/run-123/db-config-lambda.zip",
                db_config_artifact_version="db-package-version",
                db_config_artifact_sha256=hashlib.sha256(b"db package").hexdigest(),
            )

            record, public = review.create_review_record(args)

            self.assertTrue(record["sensitive_changes"])
            self.assertNotIn("aws_secretsmanager_secret_version.private", public)
            self.assertNotIn("old-secret-value", public)
            self.assertNotIn("new-secret-value", public)
            self.assertIn(record["plan_sha256"], public)
            self.assertEqual(record["plan_json_sha256"], review.sha256_file(plan_json))
            self.assertEqual(record["state_lineage"], "lineage-123")
            self.assertEqual(
                record["db_config_artifact"]["version_id"], "db-package-version"
            )

    def test_exact_plan_requires_matching_context_digest_and_live_approval(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            plan_file = root / "plan.tfplan"
            plan_file.write_bytes(b"reviewed plan bytes")
            record = {
                "plan_id": "run-123",
                "phase": "adoption",
                "commit_sha": "a" * 40,
                "aws_account_id": "254234664925",
                "region": "us-east-2",
                "terraform_version": "1.17.1",
                "provider_lock_sha256": "b" * 64,
                "configuration_sha256": "c" * 64,
                "plan_sha256": review.sha256_file(plan_file),
                "plan_json_sha256": "d" * 64,
                "state_lineage": "lineage-123",
                "state_serial": 7,
                "state_object_version": "state-version-1",
                "created_at": "2026-12-03T12:00:00Z",
                "expires_at": "2026-12-04T00:00:00Z",
                "sensitive_changes": True,
                "destructive_changes": False,
            }
            record_file = root / "record.json"
            record_file.write_text(json.dumps(record))
            args = Namespace(
                plan_file=plan_file,
                record=record_file,
                expected_plan_id="run-123",
                expected_phase="adoption",
                expected_commit_sha="a" * 40,
                expected_account_id="254234664925",
                expected_region="us-east-2",
                expected_terraform_version="1.17.1",
                expected_provider_lock_sha256="b" * 64,
                expected_configuration_sha256="c" * 64,
                expected_plan_sha256=review.sha256_file(plan_file),
                now="2026-12-03T13:00:00Z",
                for_apply=False,
                approval_reference=None,
                risk_approved_plan_sha256=None,
            )

            with contextlib.redirect_stdout(io.StringIO()):
                review.verify_plan(args)

            args.for_apply = True
            with self.assertRaisesRegex(review.PlanReviewError, "approval reference"):
                review.verify_plan(args)

            args.approval_reference = "environment:dev/run/456"
            with self.assertRaisesRegex(review.PlanReviewError, "digest-bound"):
                review.verify_plan(args)

            args.risk_approved_plan_sha256 = record["plan_sha256"]
            with contextlib.redirect_stdout(io.StringIO()):
                review.verify_plan(args)

            plan_file.write_bytes(b"different plan bytes")
            with self.assertRaisesRegex(review.PlanReviewError, "do not match"):
                review.verify_plan(args)

    def test_plan_expiry_cannot_exceed_24_hours(self):
        with self.assertRaisesRegex(review.PlanReviewError, "within 24 hours"):
            review.create_review_record(
                Namespace(
                    plan_id="run-123",
                    phase="adoption",
                    commit_sha="a" * 40,
                    provider_lock_sha256="b" * 64,
                    configuration_sha256="c" * 64,
                    account_id="254234664925",
                    region="us-east-2",
                    plan_object_key="plans/run-123/plan.tfplan",
                    plan_object_version="plan-object-version",
                    plan_json_object_key="plans/run-123/plan.json",
                    plan_json_object_version="json-object-version",
                    created_at="2026-12-03T12:00:00Z",
                    expires_at="2026-12-04T12:01:00Z",
                    state_lineage="lineage-123",
                    state_serial=7,
                    state_object_version="state-version-1",
                    plan_json=Path("/nonexistent"),
                    plan_file=Path("/nonexistent"),
                )
            )

    def test_release_plan_requires_candidate_version_and_digest(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            plan_file = root / "plan.tfplan"
            plan_file.write_bytes(b"opaque plan")
            plan_json = root / "plan.json"
            plan_json.write_text('{"resource_changes":[]}')
            args = Namespace(
                plan_id="run-123",
                phase="prepare",
                commit_sha="a" * 40,
                account_id="254234664925",
                region="us-east-2",
                terraform_version="1.17.1",
                provider_lock_sha256="b" * 64,
                configuration_sha256="c" * 64,
                plan_object_key="plans/run-123/terraform.tfplan",
                plan_object_version="plan-v1",
                plan_json_object_key="plans/run-123/terraform-plan.json",
                plan_json_object_version="json-v1",
                created_at="2026-12-03T12:00:00Z",
                expires_at="2026-12-04T00:00:00Z",
                state_lineage="lineage-123",
                state_serial=7,
                state_object_version="state-version-1",
                plan_file=plan_file,
                plan_json=plan_json,
                record_output=root / "record.json",
                summary_output=root / "summary.md",
                release_manifest_sha256="d" * 64,
                artifact_sha256="e" * 64,
                candidate_record_key=(
                    "releases/dev/candidates/" + "a" * 40 + "/123/" + "f" * 64 + ".json"
                ),
                candidate_record_version="candidate-v1",
                candidate_record_sha256="f" * 64,
            )
            record, _ = review.create_review_record(args)
            self.assertEqual(record["candidate_record_version"], "candidate-v1")

            args.candidate_record_version = "null"
            with self.assertRaisesRegex(review.PlanReviewError, "candidate key"):
                review.create_review_record(args)

    def test_expired_saved_plan_is_rejected_before_apply(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            plan_file = root / "plan.tfplan"
            plan_file.write_bytes(b"expired plan")
            record = {
                "plan_id": "run-123",
                "phase": "adoption",
                "commit_sha": "a" * 40,
                "aws_account_id": "254234664925",
                "region": "us-east-2",
                "terraform_version": "1.17.1",
                "provider_lock_sha256": "b" * 64,
                "configuration_sha256": "c" * 64,
                "plan_sha256": review.sha256_file(plan_file),
                "plan_json_sha256": "d" * 64,
                "state_lineage": "lineage-123",
                "state_serial": 7,
                "state_object_version": "state-version-1",
                "created_at": "2026-12-01T12:00:00Z",
                "expires_at": "2026-12-02T12:00:00Z",
                "sensitive_changes": False,
                "destructive_changes": False,
            }
            record_file = root / "record.json"
            record_file.write_text(json.dumps(record))
            args = Namespace(
                plan_file=plan_file,
                record=record_file,
                expected_plan_id="run-123",
                expected_phase="adoption",
                expected_commit_sha="a" * 40,
                expected_account_id="254234664925",
                expected_region="us-east-2",
                expected_terraform_version="1.17.1",
                expected_provider_lock_sha256="b" * 64,
                expected_configuration_sha256="c" * 64,
                expected_plan_sha256=review.sha256_file(plan_file),
                now="2026-12-03T12:00:00Z",
                for_apply=True,
                approval_reference="environment:dev/run/123",
                risk_approved_plan_sha256=None,
            )
            with self.assertRaisesRegex(review.PlanReviewError, "expired"):
                review.verify_plan(args)


if __name__ == "__main__":
    unittest.main()
