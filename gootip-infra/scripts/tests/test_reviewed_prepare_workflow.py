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
    def test_db_config_zip_is_saved_with_the_plan_and_restored_before_each_apply(self):
        self.assertIn('db_config_key="$key_prefix/db-config-lambda.zip"', PLAN_WORKFLOW)
        self.assertIn("--body gootip-db-config/lambda.zip", PLAN_WORKFLOW)
        self.assertIn(
            '--db-config-artifact-version "$db_config_version"', PLAN_WORKFLOW
        )
        for name in ("prepare", "prepare-reviewed", "activate"):
            job = job_section(name)
            self.assertLess(
                job.index(
                    '--artifact-root "$GITHUB_WORKSPACE"',
                    job.index("fetch_reviewed_plan.py"),
                ),
                job.index("--stage apply --log-file"),
            )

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
        self.assertIn('PLAN_RUN_ID: "47423010754"', job)
        self.assertIn(
            'PLAN_VERSION_ID: "nv37mRMF2_LvZOQmHrTHuxAtk.qcW18R"',
            job,
        )
        self.assertIn(
            'PLAN_SHA256: "8e63829b879b7646d8582fb9579b7675c2ee5dec7f51f7d61e5b2c3c997ae43e"',
            job,
        )
        self.assertIn(
            'PLAN_COMMIT_SHA: "9339b674d199749afe303ce158ae393e12623ef5"',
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
