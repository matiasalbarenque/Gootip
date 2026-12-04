from __future__ import annotations

import sys
import unittest
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SCRIPTS))

import summarize_private_plan_diagnostic as diagnostic  # noqa: E402


class PrivatePlanDiagnosticSummaryTests(unittest.TestCase):
    def test_summary_keeps_only_cause_actions_and_terraform_addresses(self):
        contents = """
Error: reading S3 bucket versioning

with aws_s3_bucket.deployment_artifacts,
on artifacts.tf line 9, in resource "aws_s3_bucket" "deployment_artifacts":
operation error S3: GetBucketVersioning, https response error StatusCode: 403,
api error AccessDenied: User arn:aws:sts::254234664925:assumed-role/secret-session
is not authorized to perform: s3:GetBucketVersioning on resource:
arn:aws:s3:::private-bucket. RequestID: secret-request-id
"""
        summary = diagnostic.summarize_diagnostic(contents)

        self.assertIn("AWS authorization denied", summary)
        self.assertIn("S3.GetBucketVersioning", summary)
        self.assertIn("s3:GetBucketVersioning", summary)
        self.assertIn("aws_s3_bucket.deployment_artifacts", summary)
        for secret in (
            "secret-session",
            "private-bucket",
            "secret-request-id",
            "254234664925",
        ):
            self.assertNotIn(secret, summary)

    def test_summary_handles_unknown_error_without_echoing_log_lines(self):
        contents = "Error: unexpected provider response containing secret-value"
        summary = diagnostic.summarize_diagnostic(contents)
        self.assertIn("Terraform/provider error", summary)
        self.assertNotIn("secret-value", summary)

    def test_recovery_workflow_reads_only_the_exact_versioned_private_object(self):
        workflow = (
            Path(__file__).resolve().parents[3]
            / ".github/workflows/recover-private-plan-diagnostic.yml"
        ).read_text()
        self.assertIn("diagnostic_key:", workflow)
        self.assertIn("diagnostic_version_id:", workflow)
        self.assertIn("DIAGNOSTIC_KEY: ${{ inputs.diagnostic_key }}", workflow)
        self.assertIn(
            "terraform-(init|plan|show|scope)-diagnostic\\.log", workflow
        )
        self.assertIn(
            "arn:aws:iam::254234664925:role/gootip/cicd/planning/gootip-ci-planning",
            workflow,
        )
        self.assertIn("s3api get-object", workflow)
        self.assertNotIn("--version-id", workflow)
        self.assertIn('actual_version_id="$(jq -r .VersionId "$metadata")"', workflow)
        self.assertIn('[[ "$actual_version_id" != "$version_id" ]]', workflow)
        self.assertIn("sanitized AWS error code:", workflow)
        self.assertIn('tee -a "$GITHUB_STEP_SUMMARY"', workflow)
        self.assertNotIn("terraform plan", workflow)
        self.assertNotIn("s3api put-object", workflow)
        self.assertNotIn("s3api delete-object", workflow)
        self.assertNotIn("list-objects", workflow)


if __name__ == "__main__":
    unittest.main()
