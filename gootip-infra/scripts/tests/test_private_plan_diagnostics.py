from __future__ import annotations

import json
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
            log_file.write_text("private terraform output")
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

    def test_workflow_packages_db_config_before_initializing_terraform(self):
        workflow = (
            Path(__file__).resolve().parents[3] / ".github/workflows/terraform-plan.yml"
        ).read_text()
        package_step = workflow.index("./gootip-db-config/scripts/package_lambda.sh")
        backend_init = workflow.index(
            "- name: Initialize canonical application backend"
        )
        self.assertLess(package_step, backend_init)
        self.assertIn("Install pinned uv for DB-config packaging", workflow)


if __name__ == "__main__":
    unittest.main()
