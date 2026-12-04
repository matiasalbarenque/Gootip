from __future__ import annotations

import re
import unittest
from pathlib import Path

WORKFLOW = (
    Path(__file__).resolve().parents[3] / ".github/workflows/deploy-dev.yml"
).read_text()
PLAN_WORKFLOW = (
    Path(__file__).resolve().parents[3] / ".github/workflows/terraform-plan.yml"
).read_text()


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

    def test_reviewed_prepare_artifacts_are_pinned_not_dispatch_inputs(self):
        inputs = WORKFLOW.split("permissions:", maxsplit=1)[0]
        self.assertNotIn("reviewed_plan_", inputs)
        self.assertNotIn("reviewed_json_", inputs)
        self.assertNotIn("reviewed_record_", inputs)
        self.assertNotIn("reviewed_supplement_", inputs)
        job = job_section("prepare-reviewed")
        self.assertIn('PLAN_RUN_ID: "47407257095"', job)
        self.assertIn(
            'PLAN_VERSION_ID: "DGmh0OLaWYeEzYFy6Q31sU.K2HScmKc_"',
            job,
        )
        self.assertIn(
            'PLAN_SHA256: "b8da846e9b170ecf386164a9612aac9b05b3328e7c5d113725af07f21a2f931c"',
            job,
        )
        self.assertIn(
            'PLAN_COMMIT_SHA: "22e6c6942b6694733ff760e5d0535c1ad30a3aaa"',
            job,
        )
        self.assertIn("head-object", job)
        self.assertIn("--expected-state-lineage", job)
        self.assertIn("--expected-state-serial", job)
        self.assertIn("lambda get-alias", job)

    def test_reusable_plan_callers_grant_only_the_called_workflow_permissions(self):
        for job_name in ("prepare-plan", "activate-plan"):
            section = job_section(job_name)
            self.assertRegex(
                section,
                r"(?m)^    permissions:\n      contents: read\n      id-token: write$",
            )
            self.assertIn("uses: ./.github/workflows/terraform-plan.yml", section)

        self.assertRegex(
            PLAN_WORKFLOW,
            r"(?m)^    permissions:\n      contents: read\n      id-token: write$",
        )
        top_level_permissions = PLAN_WORKFLOW.split("jobs:", maxsplit=1)[0]
        self.assertNotIn("id-token: write", top_level_permissions)

    def test_state_read_uses_existing_getobject_permission_and_pins_the_version(self):
        job = job_section("prepare-reviewed")
        request = re.search(
            r"aws s3api get-object \\\n(.*?)>\"\$RUNNER_TEMP/current-state-s3-metadata.json\"",
            job,
            re.DOTALL,
        )
        self.assertIsNotNone(request)
        self.assertNotIn("--version-id", request.group(0))
        self.assertIn(
            '[[ "$(jq -r .VersionId "$RUNNER_TEMP/current-state-s3-metadata.json")" == "$current_state_version" ]]',
            job,
        )
        self.assertIn('--s3-state-file "$RUNNER_TEMP/current-state-s3.json"', job)
        self.assertIn('--expected-state-serial "$state_serial"', job)


if __name__ == "__main__":
    unittest.main()
