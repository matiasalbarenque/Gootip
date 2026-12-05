import unittest
from pathlib import Path


class PlanRetentionWorkflowTests(unittest.TestCase):
    def test_cleanup_has_scoped_identity_verified_removal_and_only_sanitized_30_day_report(
        self,
    ):
        root = Path(__file__).resolve().parents[3]
        workflow = (root / ".github/workflows/deployment-cleanup.yml").read_text()
        self.assertIn('cron: "17 * * * *"', workflow)
        self.assertIn("github.ref == 'refs/heads/main'", workflow)
        self.assertIn("role/gootip/cicd/cleanup/gootip-ci-cleanup", workflow)
        self.assertIn('--consumed-prefixes "$CONSUMED_PREFIXES"', workflow)
        self.assertIn("if: always()", workflow)
        upload = workflow.split("uses: actions/upload-artifact", 1)[1]
        self.assertIn("path: ${{ runner.temp }}/plan-cleanup-report.json", upload)
        self.assertIn("retention-days: 30", upload)
        self.assertIn("name: plan-cleanup-report-${{ github.run_id }}-${{ steps.cleanup.outputs.report_id }}", upload)
        self.assertNotIn("terraform.tfplan", upload)
        self.assertNotIn("terraform-plan.json", upload)
        self.assertNotIn("terraform apply", workflow)
        self.assertNotIn("aws lambda", workflow)

    def test_successful_applies_cleanup_their_own_phase_without_redeployment(self):
        root = Path(__file__).resolve().parents[3]
        source = (root / ".github/workflows/deploy-dev.yml").read_text()
        for job, prerequisite in (
            ("cleanup-reviewed-prepare", "prepare-reviewed"),
            ("cleanup-reviewed-activation", "activate-reviewed"),
            ("cleanup-prepare", "[prepare-plan, prepare]"),
            ("cleanup-activation", "[activate-plan, activate]"),
        ):
            section = source.split(f"  {job}:\n", 1)[1].split("\n  cleanup-", 1)[0]
            self.assertIn(f"needs: {prerequisite}", section)
            self.assertIn("uses: ./.github/workflows/deployment-cleanup.yml", section)
            self.assertIn("id-token: write", section)
            self.assertNotIn("always()", section)
            self.assertIn("consumed_prefixes:", section)
        cleanup = (root / ".github/workflows/deployment-cleanup.yml").read_text()
        self.assertIn("workflow_call:", cleanup)
