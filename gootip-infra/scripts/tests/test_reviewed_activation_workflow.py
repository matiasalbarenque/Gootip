from __future__ import annotations

import unittest

from test_reviewed_prepare_workflow import WORKFLOW, job_section


class ReviewedActivationWorkflowTests(unittest.TestCase):
    def test_exact_existing_plan_is_dev_gated_without_prepare_or_sql_apply(self):
        job = job_section("activate-reviewed")
        self.assertIn("environment: dev", job)
        self.assertIn("inputs.mode == 'apply_reviewed_activation'", job)
        self.assertIn("needs: validate", job)
        self.assertIn('PLAN_ID: cms05-review-53007481585', job)
        self.assertIn('PLAN_RUN_ID: "53030769570"', job)
        self.assertIn("t3h26v_FqyN0ROCOxGVtwKFaD39eo6eh", job)
        self.assertIn("89NRCQeTi5UJny3RfFVBF3sd5zoPBtMk", job)
        self.assertIn(
            "99e21ada94d81f49bacb2c1e1532457762179dc908ed03cb525df63ca1f4cfe6", job
        )
        self.assertIn('--expected-commit-sha "$PLAN_COMMIT_SHA"', job)
        self.assertIn("85764efe6807a89d20ea53061e82943471f5d8ee", job)
        self.assertIn("36ad8873d9005ac3da0bd3467635c8ab5c01c2e8", job)
        self.assertIn('AUTH_STABLE_VERSION: "3"', job)
        self.assertIn('CORE_STABLE_VERSION: "2"', job)
        self.assertIn('AUTH_RUNNER_VERSION: "7"', job)
        self.assertIn('CORE_RUNNER_VERSION: "5"', job)
        self.assertIn("verify_release_state.py pointer", job)
        self.assertIn("verify_release_state.py snapshot", job)
        self.assertNotIn("verify_release_state.py preflight", job)
        self.assertIn(
            "gootip-infra/releases/dev/evidence/cms05-post-prepare-validation.json",
            job,
        )
        self.assertIn(
            'address: "aws_lambda_alias.gootip_core_stable[0]", actions: ["update"]',
            job,
        )
        self.assertIn(".change.before.function_version == \"1\"", job)
        self.assertIn(".change.after.function_version == \"2\"", job)
        self.assertIn(
            ".change.before.function_version == \"3\"",
            job,
        )
        self.assertNotIn("migration_protocol.py", job)
        self.assertNotIn("terraform -chdir=gootip-infra plan", job)
        self.assertIn("--expected-state-serial", job)
        for name in ("prepare-plan", "prepare", "activate-plan", "activate"):
            self.assertIn("inputs.mode == 'full_deploy'", job_section(name))

    def test_acceptance_and_promotion_order_and_private_secret_scope(self):
        job = job_section("activate-reviewed")
        stages = [
            "fetch_reviewed_plan.py \\",
            "fetch_reviewed_plan.py verify-state",
            "validate_migrations.py",
            "dev_authenticated_smoke.py authenticate",
            "--stage apply --log-file",
            "verify_release_state.py aliases",
            "dev_release_smoke.py",
            "dev_authenticated_smoke.py exercise",
            "promote_active_release.py",
            "dev_authenticated_smoke.py cleanup",
        ]
        self.assertEqual(sorted(stages, key=job.index), stages)
        self.assertIn("history_sha256", job)
        self.assertIn(
            '--authenticated-smoke-report "$RUNNER_TEMP/authenticated-smoke-report.json"',
            job,
        )
        self.assertEqual(WORKFLOW.count("${{ secrets.DEV_SMOKE_PASSWORD }}"), 1)
        self.assertIn(
            "if: always()", job.split("Revoke the private test session", 1)[1]
        )
        self.assertNotIn(
            "if: always()",
            job.split("Promote the verified active release pointer", 1)[0],
        )


if __name__ == "__main__":
    unittest.main()
