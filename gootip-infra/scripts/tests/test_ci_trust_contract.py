import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]


class CiTrustContractTests(unittest.TestCase):
    def test_untrusted_pr_checks_have_no_cloud_identity_or_deployment_secrets(self):
        source = (ROOT / ".github/workflows/ci.yml").read_text()
        self.assertIn("  pull_request:", source)
        self.assertNotIn("pull_request_target", source)
        self.assertIn("permissions:\n  contents: read", source)
        for forbidden in (
            "id-token: write",
            "configure-aws-credentials",
            "${{ secrets.",
            "continue-on-error: true",
        ):
            self.assertNotIn(forbidden, source)
        self.assertIn("persist-credentials: false", source)
        for name in ("publish-dev-release.yml", "terraform-plan.yml", "deploy-dev.yml"):
            cloud = (ROOT / ".github/workflows" / name).read_text()
            self.assertNotIn("\n  pull_request:", cloud)
            self.assertIn("refs/heads/main", cloud)

    def test_cache_hits_cannot_skip_frozen_install_and_toolchains_share_pins(self):
        source = (ROOT / ".github/workflows/ci.yml").read_text()
        self.assertIn("cache: pnpm", source)
        self.assertNotRegex(source, r"if:.*cache")
        self.assertEqual(source.count("- run: pnpm install --frozen-lockfile"), 5)
        self.assertIn("uv sync --locked", source)
        self.assertIn("node-version-file: .nvmrc", source)
        pins = {
            json.loads((ROOT / project / "package.json").read_text())["packageManager"]
            for project in ("gootip-auth", "gootip-core", "gootip-front")
        }
        self.assertEqual(len(pins), 1)
        self.assertRegex(next(iter(pins)), r"^pnpm@\d+\.\d+\.\d+")
        self.assertRegex((ROOT / ".nvmrc").read_text().strip(), r"^\d+\.\d+\.\d+$")

    def test_required_checks_and_mocked_rollback_are_part_of_full_ci(self):
        rules = json.loads((ROOT / ".github/rulesets/main.json").read_text())
        checks = next(
            r["parameters"]
            for r in rules["rules"]
            if r["type"] == "required_status_checks"
        )
        self.assertEqual(rules["enforcement"], "active")
        self.assertTrue(checks["strict_required_status_checks_policy"])
        self.assertEqual(
            {c["context"] for c in checks["required_status_checks"]},
            {
                "Auth",
                "Core",
                "Frontend",
                "DB-config",
                "Release artifacts and infrastructure",
                "PostgreSQL integration",
            },
        )
        source = (ROOT / ".github/workflows/ci.yml").read_text()
        self.assertIn("tests/release_rollback.tftest.hcl", source)
        self.assertIn("verify_mocked_rollback.py", source)
        self.assertLess(
            source.index("- run: ./scripts/package_lambda.sh"),
            source.index("Exercise rollback with mocked AWS"),
        )
        self.assertIn("|| terraform_status=$?", source)
