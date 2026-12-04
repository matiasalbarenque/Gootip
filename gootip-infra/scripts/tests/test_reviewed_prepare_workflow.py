from __future__ import annotations

import re
import unittest
from pathlib import Path

WORKFLOW = (Path(__file__).resolve().parents[3] / ".github/workflows/deploy-dev.yml").read_text()


def job_section(name: str) -> str:
    match = re.search(
        rf"(?ms)^  {re.escape(name)}:\n(.*?)(?=^  [A-Za-z0-9_-]+:\n|\Z)",
        WORKFLOW,
    )
    if not match:
        raise AssertionError(f"workflow job {name!r} is missing")
    return match.group(1)


class ReviewedPrepareWorkflowTests(unittest.TestCase):
    def test_reviewed_prepare_is_dev_gated_and_has_no_later_release_phases(self):
        job = job_section("prepare-reviewed")
        self.assertIn(
            "if: github.ref == 'refs/heads/main' && inputs.mode == 'apply_reviewed_prepare'",
            job,
        )
        self.assertIn("environment: dev", job)
        self.assertIn("terraform -chdir=gootip-infra apply -input=false -no-color", job)
        self.assertIn('"$RUNNER_TEMP/verified-prepare-plan/terraform.tfplan"', job)
        self.assertNotIn("terraform -chdir=gootip-infra plan", job)
        self.assertNotIn("migration_protocol.py", job)
        self.assertNotIn("promote_active_release.py", job)
        self.assertNotIn("active.json", job)

    def test_normal_deploy_and_activation_jobs_are_exclusive_to_full_mode(self):
        for job_name in ("prepare-plan", "prepare", "activate-plan", "activate"):
            section = job_section(job_name)
            self.assertIn("inputs.mode == 'full_deploy'", section)

    def test_every_reviewed_prepare_dispatch_input_has_a_declared_type(self):
        self.assertIn(
            "reviewed_supplement_sha256:\n"
            "        description: Exact supplemental review SHA-256\n"
            "        required: false\n"
            "        type: string",
            WORKFLOW,
        )


if __name__ == "__main__":
    unittest.main()
