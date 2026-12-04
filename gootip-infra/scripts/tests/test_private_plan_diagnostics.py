from __future__ import annotations

import json
import io
import os
import subprocess
import sys
import tempfile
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
        self.assertEqual(
            diagnostics.diagnostic_key("plan-1", "12345", "prepare", "scope"),
            "plans/plan-1/12345/prepare/terraform-scope-diagnostic.log",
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

    def test_scope_summary_reports_only_sanitized_plan_scope_metadata(self):
        from summarize_private_plan_diagnostic import summarize_diagnostic

        summary = summarize_diagnostic(
            json.dumps(
                {
                    "phase": "prepare",
                    "unexpected_resources": [
                        {
                            "address": "aws_rds_cluster.main",
                            "actions": ["update"],
                        }
                    ],
                    "changed_output_names": ["api_url"],
                    "aws_error_code": None,
                    "private_value": "must-not-appear",
                }
            )
        )
        self.assertIn("aws_rds_cluster.main (update)", summary)
        self.assertIn("api_url", summary)
        self.assertIn("none (scope check, not an AWS denial)", summary)
        self.assertNotIn("must-not-appear", summary)

    @patch("private_plan_diagnostics.subprocess.run")
    def test_upload_is_versioned_encrypted_and_verified_by_exact_version(self, run):
        with tempfile.TemporaryDirectory() as directory:
            log_file = Path(directory) / "terraform.log"
            log_file.write_text("private terraform output")
            run.side_effect = [
                subprocess.CompletedProcess(
                    args=[],
                    returncode=0,
                    stdout=json.dumps({"VersionId": "version-1"}),
                    stderr="",
                ),
                subprocess.CompletedProcess(
                    args=[],
                    returncode=0,
                    stdout=json.dumps(
                        {
                            "VersionId": "version-1",
                            "ContentLength": log_file.stat().st_size,
                            "ServerSideEncryption": "AES256",
                        }
                    ),
                    stderr="",
                ),
            ]
            key, version = diagnostics.upload_diagnostic(
                log_file,
                plan_id="plan-1",
                run_id="12345",
                phase="prepare",
                stage="plan",
            )
        self.assertEqual(
            key, "plans/plan-1/12345/prepare/terraform-plan-diagnostic.log"
        )
        self.assertEqual(version, "version-1")
        put_command = run.call_args_list[0].args[0]
        self.assertEqual(
            put_command[put_command.index("--bucket") + 1], diagnostics.BUCKET
        )
        self.assertEqual(
            put_command[put_command.index("--expected-bucket-owner") + 1],
            "254234664925",
        )
        self.assertEqual(
            put_command[put_command.index("--server-side-encryption") + 1],
            "AES256",
        )
        head_command = run.call_args_list[1].args[0]
        self.assertEqual(head_command[1:3], ["s3api", "head-object"])
        self.assertEqual(
            head_command[head_command.index("--key") + 1],
            key,
        )
        self.assertNotIn("--version-id", head_command)

    @patch("private_plan_diagnostics.subprocess.run")
    def test_failed_upload_raises_sanitized_error_with_key_and_status(self, run):
        run.return_value = subprocess.CompletedProcess(
            args=[],
            returncode=1,
            stdout="",
            stderr="An error occurred (AccessDenied) private AWS error detail",
        )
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
        self.assertEqual(
            raised.exception.key,
            "plans/plan-1/12345/prepare/terraform-plan-diagnostic.log",
        )
        self.assertEqual(raised.exception.status, "upload_failed")
        self.assertEqual(raised.exception.aws_error_code, "AccessDenied")
        self.assertNotIn("private AWS error detail", str(raised.exception))

    @patch("private_plan_diagnostics.subprocess.run")
    def test_cli_reports_key_and_version_when_verification_fails(self, run):
        with tempfile.TemporaryDirectory() as directory:
            log_file = Path(directory) / "terraform.log"
            log_file.write_text("private terraform output")
            run.side_effect = [
                subprocess.CompletedProcess(
                    args=[],
                    returncode=0,
                    stdout=json.dumps({"VersionId": "version-2"}),
                    stderr="",
                ),
                subprocess.CompletedProcess(
                    args=[],
                    returncode=1,
                    stdout="",
                    stderr="private AWS head error",
                ),
            ]
            output = io.StringIO()
            error = io.StringIO()
            with (
                patch.object(
                    sys,
                    "argv",
                    [
                        "private_plan_diagnostics.py",
                        "--log-file",
                        str(log_file),
                        "--plan-id",
                        "plan-1",
                        "--run-id",
                        "12345",
                        "--phase",
                        "prepare",
                        "--stage",
                        "plan",
                    ],
                ),
                patch("sys.stdout", output),
                patch("sys.stderr", error),
            ):
                result = diagnostics.main()
        self.assertEqual(result, 1)
        record = json.loads(output.getvalue())
        self.assertEqual(
            record["key"],
            "plans/plan-1/12345/prepare/terraform-plan-diagnostic.log",
        )
        self.assertEqual(record["version_id"], "version-2")
        self.assertEqual(record["status"], "uploaded_unverified")
        self.assertIsNone(record["aws_error_code"])
        self.assertNotIn("private AWS head error", error.getvalue())

    def test_workflow_captures_each_terraform_command_without_echoing_raw_logs(self):
        workflow = (
            Path(__file__).resolve().parents[3] / ".github/workflows/terraform-plan.yml"
        ).read_text()
        self.assertEqual(workflow.count("private_plan_diagnostics.py"), 4)
        for stage in ("init", "plan", "show", "scope"):
            self.assertIn(f"--stage {stage}", workflow)
        self.assertIn("Private Terraform diagnostic capture:", workflow)
        self.assertEqual(workflow.count("Upload and verification result:"), 5)
        self.assertEqual(workflow.count("VersionId:"), 5)
        self.assertEqual(workflow.count("Sanitized AWS error code:"), 4)
        self.assertIn("terraform-plan-review.json", workflow)
        recovery_workflow = (
            Path(__file__).resolve().parents[3]
            / ".github/workflows/recover-private-plan-diagnostic.yml"
        ).read_text()
        self.assertIn("analyze_private_plan_outputs.py", recovery_workflow)
        self.assertEqual(workflow.count("terraform-plan-diagnostic-capture.json"), 1)
        self.assertIn("terraform-init-diagnostic-capture.json", workflow)
        self.assertIn("terraform-show-diagnostic-capture.json", workflow)
        self.assertNotIn(
            "private_plan_diagnostics.py \\\n"
            "          > /dev/null",
            workflow,
        )
        self.assertNotIn('cat "$private_dir/terraform-plan.log"', workflow)
        diagnostics_source = (
            Path(__file__).resolve().parents[1] / "private_plan_diagnostics.py"
        ).read_text()
        self.assertIn('"key": key', diagnostics_source)
        self.assertIn('"version_id": version_id', diagnostics_source)
        self.assertIn('"head-object"', diagnostics_source)
        self.assertIn('metadata.get("VersionId") != version_id', diagnostics_source)
        self.assertIn('"ContentLength"', diagnostics_source)
        self.assertIn('"ServerSideEncryption"', diagnostics_source)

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
            "s3:ListTagsForResource",
            "s3:GetEncryptionConfiguration",
            "s3:GetLifecycleConfiguration",
            "s3:GetReplicationConfiguration",
            "s3:ListBucket",
            "ec2:DescribeVpcAttribute",
            "ec2:DescribeInstanceConnectEndpoints",
            "ec2:DescribeInstanceAttribute",
            "ec2:DescribeInstanceCreditSpecifications",
            "ec2:DescribeInstances",
            "ec2:DescribeNetworkAcls",
            "ec2:DescribeInstanceStatus",
            "ec2:DescribeInstanceTypes",
            "ec2:DescribePrefixLists",
            "ec2:DescribeSecurityGroupRules",
            "ec2:DescribeTags",
            "ec2:DescribeVolumes",
            "cloudwatch:DescribeAlarms",
            "cloudwatch:ListTagsForResource",
            "lambda:GetPolicy",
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
        self.assertIn("local.cicd_auth_stable_function_arn", policy)
        self.assertIn("local.cicd_core_stable_function_arn", policy)
        self.assertIn("function:gootip-auth-${var.env}:stable", policy)
        self.assertIn("function:gootip-core-${var.env}:stable", policy)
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
        self.assertIn("values   = [var.aws_region]", regional_reads)
        self.assertIn('"ec2:DescribeTags"', regional_reads)
        self.assertIn('"ec2:DescribeNetworkAcls"', regional_reads)
        self.assertIn('"ec2:DescribeInstanceStatus"', regional_reads)
        stable_lambda_reads = refresh_policy.split(
            'sid    = "ReadExactStableLambdaPolicies"',
            1,
        )[1].split("\n  statement {", 1)[0]
        self.assertIn('"lambda:GetPolicy"', stable_lambda_reads)
        self.assertIn("local.cicd_auth_stable_function_arn", stable_lambda_reads)
        self.assertIn("local.cicd_core_stable_function_arn", stable_lambda_reads)
        alarm_reads = refresh_policy.split(
            'sid    = "ReadExactOperationalAlarms"',
            1,
        )[1].split("\n  statement {", 1)[0]
        self.assertIn('"cloudwatch:DescribeAlarms"', alarm_reads)
        self.assertIn('"cloudwatch:ListTagsForResource"', alarm_reads)
        self.assertIn("local.observability_alarm_arns", alarm_reads)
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
        artifact_bucket_reads = refresh_policy.split(
            'sid    = "ReadExactReleaseArtifactBucketConfiguration"',
            1,
        )[1].split("\n  statement {", 1)[0]
        self.assertIn('"s3:ListTagsForResource"', artifact_bucket_reads)
        self.assertIn("local.cicd_artifact_bucket_arn", artifact_bucket_reads)
        self.assertIn('variable = "s3:ResourceAccount"', artifact_bucket_reads)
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
