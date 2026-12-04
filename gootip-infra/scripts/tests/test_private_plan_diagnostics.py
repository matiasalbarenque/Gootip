from __future__ import annotations

import json
import os
import tempfile
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

SCRIPTS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SCRIPTS))

import private_plan_diagnostics as diagnostics  # noqa: E402


class PrivatePlanDiagnosticTests(unittest.TestCase):
    def test_key_is_confined_to_exact_run_phase_and_diagnostic_stage(self):
        self.assertEqual(
            diagnostics.diagnostic_key("plan-1", "12345", "prepare", "plan"),
            "plans/plan-1/12345/prepare/terraform-plan-diagnostic.log",
        )
        for values in (
            ("../plan", "12345", "prepare", "plan"),
            ("plan", "../12345", "prepare", "plan"),
            ("plan", "12345", "activate", "state"),
        ):
            with (
                self.subTest(values=values),
                self.assertRaises(diagnostics.DiagnosticUploadError),
            ):
                diagnostics.diagnostic_key(*values)

    @patch("private_plan_diagnostics.subprocess.run")
    def test_upload_is_versioned_encrypted_and_does_not_expose_aws_errors(self, run):
        run.return_value.returncode = 0
        run.return_value.stdout = json.dumps({"VersionId": "version-1"})
        with tempfile.TemporaryDirectory() as directory:
            log_file = Path(directory) / "terraform.log"
            summary_file = Path(directory) / "summary.md"
            log_file.write_text("private terraform output")
            with patch.dict(os.environ, {"GITHUB_STEP_SUMMARY": str(summary_file)}):
                key, version = diagnostics.upload_diagnostic(
                    log_file,
                    plan_id="plan-1",
                    run_id="12345",
                    phase="prepare",
                    stage="plan",
                )
            summary = summary_file.read_text()
        self.assertEqual(
            key, "plans/plan-1/12345/prepare/terraform-plan-diagnostic.log"
        )
        self.assertEqual(version, "version-1")
        self.assertIn(f"s3://{diagnostics.BUCKET}/{key}", summary)
        self.assertIn("`version-1`", summary)
        self.assertNotIn("private terraform output", summary)
        command = run.call_args.args[0]
        self.assertEqual(command[command.index("--bucket") + 1], diagnostics.BUCKET)
        self.assertEqual(
            command[command.index("--expected-bucket-owner") + 1], "254234664925"
        )
        self.assertEqual(
            command[command.index("--server-side-encryption") + 1], "AES256"
        )

    @patch("private_plan_diagnostics.subprocess.run")
    def test_failed_upload_raises_only_sanitized_error(self, run):
        run.return_value.returncode = 1
        run.return_value.stdout = ""
        run.return_value.stderr = "private AWS error detail"
        with tempfile.TemporaryDirectory() as directory:
            log_file = Path(directory) / "terraform.log"
            log_file.write_text("private terraform output")
            with self.assertRaises(diagnostics.DiagnosticUploadError) as raised:
                diagnostics.upload_diagnostic(
                    log_file,
                    plan_id="plan-1",
                    run_id="12345",
                    phase="prepare",
                    stage="plan",
                )
        self.assertNotIn("private AWS error detail", str(raised.exception))

    def test_workflow_captures_each_terraform_command_without_echoing_raw_logs(self):
        workflow = (
            Path(__file__).resolve().parents[3] / ".github/workflows/terraform-plan.yml"
        ).read_text()
        self.assertEqual(workflow.count("private_plan_diagnostics.py"), 3)
        for stage in ("init", "plan", "show"):
            self.assertIn(f"--stage {stage}", workflow)
        self.assertIn("diagnostic is private and expires after 24 hours", workflow)
        self.assertNotIn('cat "$private_dir/terraform-plan.log"', workflow)
        diagnostics_source = (
            Path(__file__).resolve().parents[1] / "private_plan_diagnostics.py"
        ).read_text()
        self.assertIn("GITHUB_STEP_SUMMARY", diagnostics_source)
        self.assertIn("s3://{BUCKET}/{key}", diagnostics_source)
        self.assertIn("Version ID:", diagnostics_source)

    def test_workflow_stages_live_db_config_before_initializing_terraform(self):
        workflow = (
            Path(__file__).resolve().parents[3] / ".github/workflows/terraform-plan.yml"
        ).read_text()
        package_step = workflow.index("--db-config-output")
        backend_init = workflow.index(
            "- name: Initialize canonical application backend"
        )
        self.assertLess(package_step, backend_init)
        self.assertIn("Stage and verify deployed DB-config package", workflow)

    def test_workflow_pins_rds_ca_layer_before_plan_and_checks_candidate_bytes(self):
        workflow = (
            Path(__file__).resolve().parents[3] / ".github/workflows/terraform-plan.yml"
        ).read_text()
        package_step = workflow.index("Package and verify the pinned RDS CA layer")
        candidate_fetch = workflow.index(
            "Fetch and verify the exact candidate and artifact versions"
        )
        candidate_check = workflow.index(
            "Verify staged candidate RDS CA layer against pinned digest"
        )
        backend_init = workflow.index(
            "- name: Initialize canonical application backend"
        )
        self.assertLess(package_step, backend_init)
        self.assertLess(candidate_fetch, candidate_check)
        self.assertLess(candidate_check, backend_init)
        self.assertGreaterEqual(workflow.count("verify_rds_ca_layer.sh"), 2)

    def test_planning_read_permissions_are_scoped_to_refresh_resources(self):
        policy = (Path(__file__).resolve().parents[2] / "bootstrap/cicd.tf").read_text()
        admin_policy = (
            Path(__file__).resolve().parents[2] / "bootstrap/iam.tf"
        ).read_text()
        for action in (
            "s3:GetAccelerateConfiguration",
            "s3:GetBucketAcl",
            "s3:GetBucketCORS",
            "s3:GetBucketLogging",
            "s3:GetBucketObjectLockConfiguration",
            "s3:GetBucketOwnershipControls",
            "s3:GetBucketPublicAccessBlock",
            "s3:GetBucketRequestPayment",
            "s3:GetBucketTagging",
            "s3:GetBucketVersioning",
            "s3:GetBucketWebsite",
            "s3:GetEncryptionConfiguration",
            "s3:GetLifecycleConfiguration",
            "s3:GetReplicationConfiguration",
            "s3:ListBucket",
            "ec2:DescribeVpcAttribute",
            "ec2:DescribeInstanceConnectEndpoints",
            "ec2:DescribeInstanceAttribute",
            "ec2:DescribeInstanceCreditSpecifications",
            "ec2:DescribeInstances",
            "ec2:DescribeInstanceTypes",
            "ec2:DescribePrefixLists",
            "ec2:DescribeSecurityGroupRules",
            "ec2:DescribeVolumes",
            "s3:GetBucketPolicy",
            "logs:ListTagsForResource",
            "rds:DescribeDBParameters",
            "rds:ListTagsForResource",
            "sns:GetTopicAttributes",
            "sns:GetSubscriptionAttributes",
            "sns:ListTagsForResource",
            "budgets:ViewBudget",
            "budgets:ListTagsForResource",
        ):
            self.assertIn(action, policy)
        self.assertIn("local.db_config_logs_policy_arn", policy)
        self.assertIn("local.db_config_vpc_policy_arn", policy)
        self.assertIn('apis/nzdgsp46z3"', policy)
        self.assertIn('"apigateway:GET"', policy)
        refresh_policy = policy.split(
            'data "aws_iam_policy_document" "cicd_planning_refresh_permissions" {',
            1,
        )[1].split('data "aws_iam_policy_document" "cicd_publishing_permissions" {', 1)[
            0
        ]
        for write_action in (
            "s3:PutObject",
            "s3:PutBucketPolicy",
            "iam:PassRole",
            "iam:CreateRole",
            "apigateway:POST",
            "apigateway:PATCH",
        ):
            self.assertNotIn(write_action, refresh_policy)
        regional_reads = refresh_policy.split(
            'sid    = "ReadRegionalTerraformRefreshInventory"',
            1,
        )[1].split("\n  statement {", 1)[0]
        self.assertIn('resources = ["*"]', regional_reads)
        self.assertIn('"aws:RequestedRegion"', regional_reads)
        for resource_scope in (
            "resources = [local.cicd_artifact_bucket_arn]",
            "resources = [local.observability_topic_arn]",
            "resources = [local.observability_budget_arn]",
            "subgrp:${var.project}-${var.env}",
            "local.foundation_parameter_group_arn",
            "local.postgres18_parameter_group_arn",
        ):
            self.assertIn(resource_scope, refresh_policy)
        self.assertIn("s3:ResourceAccount", refresh_policy)
        self.assertIn("aws:ResourceTag/purpose", refresh_policy)
        self.assertNotIn("sns:ListSubscriptionsByTopic", refresh_policy)
        generic_attach = admin_policy.split(
            'sid       = "AttachOnlyReviewedCicdPolicies"',
            1,
        )[1].split("\n  statement {", 1)[0]
        self.assertNotIn("cicd_planning_refresh_policy_arn", generic_attach)
        exact_attach = admin_policy.split(
            'sid       = "AttachExactPlanningRefreshPolicy"',
            1,
        )[1].split("\n  statement {", 1)[0]
        self.assertIn('local.cicd_role_arns["planning"]', exact_attach)
        self.assertIn("local.cicd_planning_refresh_policy_arn", exact_attach)


if __name__ == "__main__":
    unittest.main()
