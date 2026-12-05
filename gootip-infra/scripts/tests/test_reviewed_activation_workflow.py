from __future__ import annotations

import unittest

from test_reviewed_prepare_workflow import WORKFLOW, job_section


class ReviewedActivationWorkflowTests(unittest.TestCase):
    def test_exact_existing_plan_is_dev_gated_without_prepare_or_sql_apply(self):
        job = job_section("activate-reviewed")
        self.assertIn("environment: dev", job)
        self.assertIn("inputs.mode == 'apply_reviewed_activation'", job)
        self.assertIn("needs: validate", job)
        self.assertIn("Zd04rF29GPu0WV7MFoJH03W2zqUsvLsm", job)
        self.assertIn("DhPzZsbUD9_0XT9jJqn3USU2GLw.5ogm", job)
        self.assertIn(
            "6b7b3a86149516f9f2c98ef7f8771271cb567b95617ec083d19d194da767dd50", job
        )
        self.assertIn('--expected-commit-sha "$PLAN_COMMIT_SHA"', job)
        self.assertIn("b1e29e75425d1340e36e28b686da513b090ac4d3", job)
        self.assertIn("a49616a69cde3dbab6c6713330f93cf6bd2ad22e", job)
        self.assertNotIn("migration_protocol.py", job)
        self.assertNotIn("terraform -chdir=gootip-infra plan", job)
        self.assertIn("--expected-state-serial", job)
        self.assertIn("| length == 0", job)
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
