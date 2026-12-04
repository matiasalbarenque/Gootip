from __future__ import annotations

import sys
import unittest
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SCRIPTS))

import review_private_saved_plan as private_plan


class PrivateSavedPlanReviewTests(unittest.TestCase):
    def test_review_record_must_bind_exact_plan_and_json_versions_and_hashes(self):
        record = {
            "plan_id": private_plan.PLAN_ID,
            "phase": "prepare",
            "commit_sha": "22e6c6942b6694733ff760e5d0535c1ad30a3aaa",
            "plan_object_key": "plans/x/prepare/terraform.tfplan",
            "plan_object_version": "binary-version",
            "plan_sha256": "a" * 64,
            "plan_json_object_key": "plans/x/prepare/terraform-plan.json",
            "plan_json_object_version": "json-version",
            "plan_json_sha256": "b" * 64,
            "candidate_record_key": (
                "releases/dev/candidates/22e6c6942b6694733ff760e5d0535c1ad30a3aaa/"
                "47406515170/61499fc5b5207a6e0e346bdc274bca8281fc28181e4750d8e24f26aa4b20abed.json"
            ),
            "candidate_record_version": "FfwFuD0thudDW09cvuSskWjb5goHpRya",
            "candidate_record_sha256": "61499fc5b5207a6e0e346bdc274bca8281fc28181e4750d8e24f26aa4b20abed",
        }
        private_plan.verify_artifact_links(
            record,
            "plans/x/prepare/terraform.tfplan",
            "binary-version",
            "a" * 64,
            "plans/x/prepare/terraform-plan.json",
            "json-version",
            "b" * 64,
        )
        with self.assertRaisesRegex(ValueError, "not linked"):
            private_plan.verify_artifact_links(
                record,
                "plans/x/prepare/terraform.tfplan",
                "different-version",
                "a" * 64,
                "plans/x/prepare/terraform-plan.json",
                "json-version",
                "b" * 64,
            )

    def test_summary_reports_only_addresses_actions_and_field_names(self):
        stable = {
            "actions": ["no-op"],
            "before": {"version": "1"},
            "after": {"version": "1"},
        }
        addresses = {
            "aws_lambda_function.gootip_auth[0]": stable,
            "aws_lambda_function.gootip_core[0]": stable,
            "aws_lambda_alias.gootip_auth_stable[0]": stable,
            "aws_lambda_alias.gootip_core_stable[0]": stable,
            "aws_lambda_function.core_migrations[0]": {
                "actions": ["update"],
                "before": {
                    "description": "old",
                    "environment": {"variables": {"TOKEN": "secret"}},
                },
                "after": {
                    "description": "new",
                    "environment": {"variables": {"TOKEN": "new-secret"}},
                },
            },
        }
        summary = private_plan.safe_summary(
            {
                "resource_changes": [
                    {"address": address, "change": change}
                    for address, change in addresses.items()
                ]
            },
            {
                "plan_sha256": "f" * 64,
                "expires_at": "2026-12-05T19:21:07Z",
                "candidate_record_key": "candidate-key",
                "candidate_record_version": "candidate-version",
                "candidate_record_sha256": "e" * 64,
                "configuration_sha256": "c" * 64,
                "provider_lock_sha256": "d" * 64,
                "state_lineage": "lineage",
                "state_serial": 107,
                "state_object_version": "state-version",
            },
            {
                "binary": ("binary-version", "a" * 64),
                "json": ("json-version", "b" * 64),
                "record": ("record-version", "c" * 64),
            },
        )
        self.assertIn("`aws_lambda_function.core_migrations[0]`", summary)
        self.assertIn("`description`, `environment.variables.TOKEN`", summary)
        self.assertNotIn("secret", summary)
        self.assertIn("aws_lambda_alias.gootip_core_stable[0]", summary)


if __name__ == "__main__":
    unittest.main()
