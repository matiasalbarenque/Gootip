from __future__ import annotations

import os
import stat
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "run_terraform_with_diagnostics.py"


class TerraformDiagnosticExecutionTests(unittest.TestCase):
    def test_failure_is_visible_and_sanitized_without_retrying_or_hiding_exit_code(
        self,
    ):
        raw = """Error: Invalid function argument
on lambda.tf line 173:
no file exists at "/private/secret-directory/gootip-db-config/lambda.zip".
password=secret-value
"""
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            terraform = root / "terraform"
            marker = root / "attempts"
            terraform.write_text(
                "#!/usr/bin/env python3\nfrom pathlib import Path\n"
                f"with Path({str(marker)!r}).open('a') as f: f.write('attempt\\n')\n"
                f"print({raw!r})\nraise SystemExit(37)\n"
            )
            terraform.chmod(0o700)
            log = root / "terraform.log"
            log.touch(mode=0o644)
            summary = root / "summary.md"
            result = subprocess.run(
                [
                    sys.executable,
                    str(SCRIPT),
                    "--stage",
                    "apply",
                    "--log-file",
                    str(log),
                    "--",
                    "terraform",
                    "apply",
                    "approved.tfplan",
                ],
                env={
                    **os.environ,
                    "PATH": str(root) + os.pathsep + os.environ["PATH"],
                    "GITHUB_STEP_SUMMARY": str(summary),
                },
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(result.returncode, 37)
            self.assertEqual(marker.read_text(), "attempt\n")
            self.assertIn(raw, log.read_text())
            self.assertEqual(stat.S_IMODE(log.stat().st_mode), 0o600)
            self.assertIn("::error title=Terraform apply failed::", result.stdout)
            for output in (result.stdout, result.stderr, summary.read_text()):
                self.assertNotIn("secret-value", output)
                self.assertNotIn("secret-directory", output)
            for output in (result.stdout, summary.read_text()):
                self.assertIn("exit 37", output)
                self.assertIn("gootip-db-config/lambda.zip", output)
                self.assertIn("lambda.tf:173", output)

    def test_success_reports_counts_without_printing_resource_outputs(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            terraform = root / "terraform"
            terraform.write_text(
                "#!/usr/bin/env python3\n"
                "print('Apply complete! Resources: 0 added, 2 changed, 0 destroyed.')\n"
                "print('Outputs: private-value')\n"
            )
            terraform.chmod(0o700)
            result = subprocess.run(
                [
                    sys.executable,
                    str(SCRIPT),
                    "--stage",
                    "apply",
                    "--log-file",
                    str(root / "log"),
                    "--",
                    "terraform",
                    "apply",
                    "approved.tfplan",
                ],
                env={
                    **os.environ,
                    "PATH": str(root) + os.pathsep + os.environ["PATH"],
                    "GITHUB_STEP_SUMMARY": str(root / "summary"),
                },
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(result.returncode, 0)
            self.assertIn("0 added, 2 changed, 0 destroyed", result.stdout)
            self.assertNotIn("private-value", result.stdout)

    def test_all_deployment_init_and_apply_commands_use_visible_diagnostics(self):
        workflow = (SCRIPT.parents[2] / ".github/workflows/deploy-dev.yml").read_text()
        self.assertEqual(workflow.count("run_terraform_with_diagnostics.py"), 8)
        self.assertEqual(workflow.count("--stage init --log-file"), 4)
        self.assertEqual(workflow.count("--stage apply --log-file"), 4)
        self.assertNotIn('>"$RUNNER_TEMP/terraform-apply.log" 2>&1', workflow)
        self.assertNotIn('>"$RUNNER_TEMP/terraform-init.log" 2>&1', workflow)


if __name__ == "__main__":
    unittest.main()
