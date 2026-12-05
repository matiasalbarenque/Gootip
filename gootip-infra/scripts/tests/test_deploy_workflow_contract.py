from __future__ import annotations

import unittest
from pathlib import Path

WORKFLOW = Path(__file__).resolve().parents[3] / ".github/workflows/deploy-dev.yml"


class DeploymentWorkflowContractTests(unittest.TestCase):
    def test_step_nine_validation_is_isolated_and_candidate_pinned(self):
        source = WORKFLOW.read_text()
        start = source.index("  validate-migrations:\n")
        end = source.index("  resolve-activation-targets:\n", start)
        job = source[start:end]

        self.assertIn(
            "if: github.ref == 'refs/heads/main' && inputs.mode == 'validate_migrations'",
            job,
        )
        self.assertIn("environment: dev", job)
        self.assertIn("id-token: write", job)
        self.assertIn("a49616a69cde3dbab6c6713330f93cf6bd2ad22e", job)
        self.assertIn("prepared_release_versions.py", job)
        self.assertIn("validate_migrations.py", job)
        self.assertNotIn("migration_protocol.py", job)
        self.assertNotIn("terraform", job)
        self.assertNotIn("active.json", job)

    def test_step_ten_has_a_candidate_pinned_plan_only_path(self):
        source = WORKFLOW.read_text()
        start = source.index("  resolve-activation-targets:\n")
        end = source.index("  prepare:\n", start)
        section = source[start:end]

        self.assertIn("inputs.mode == 'plan_activation_only'", section)
        self.assertIn("    environment: dev", section)
        self.assertIn("verify_migration_results.py", section)
        self.assertIn("prepared_release_versions.py", section)
        self.assertIn("--api-only", section)
        self.assertIn("phase: activate", section)
        self.assertIn("candidate_commit_sha: a49616a69cde3dbab6c6713330f93cf6bd2ad22e", section)
        self.assertNotIn("migration_protocol.py", section)
        self.assertNotIn("terraform apply", section)
        self.assertNotIn("promote_active_release.py", section)

        planner = (WORKFLOW.parents[0] / "terraform-plan.yml").read_text()
        self.assertIn('CANDIDATE_COMMIT_SHA: ${{ inputs.candidate_commit_sha || github.sha }}', planner)
        self.assertIn('releases/dev/candidates/"$CANDIDATE_COMMIT_SHA"/*', planner)
        self.assertIn('[[ "$CANDIDATE_KEY" == releases/dev/candidates/a49616a69cde3dbab6c6713330f93cf6bd2ad22e/', planner)

    def test_two_approval_gates_are_serialized_and_promotion_is_last(self):
        source = WORKFLOW.read_text()
        prepare = source.index("  prepare:\n")
        activation_plan = source.index("  activate-plan:\n")
        activate = source.index("  activate:\n")
        activation_end = source.index("  activate-reviewed:\n", activate)
        smoke = source.index("- name: Run bounded unauthenticated smoke checks")
        promote = source.index("- name: Promote the verified active release pointer")

        self.assertIn("cancel-in-progress: false", source)
        self.assertIn("environment: dev", source[prepare:activation_plan])
        self.assertIn("environment: dev", source[activate:activation_end])
        self.assertIn("needs: [validate, prepare, activate-plan]", source[activate:activation_end])
        self.assertLess(prepare, activation_plan)
        self.assertLess(activation_plan, activate)
        self.assertLess(smoke, promote)
        self.assertIn("Revalidate release state and migration evidence", source[activate:activation_end])
        self.assertNotIn("if: always()", source[activate:activation_end])

    def test_workflow_has_no_unapproved_trigger_or_unconditional_active_write(self):
        source = WORKFLOW.read_text()
        self.assertIn("workflow_dispatch:", source)
        self.assertNotIn("push:", source)
        self.assertNotIn("workflow_run:", source)
        self.assertIn("PromoteVerifiedActiveReleasePointer", (WORKFLOW.parents[2] / "gootip-infra/bootstrap/cicd.tf").read_text())


if __name__ == "__main__":
    unittest.main()
