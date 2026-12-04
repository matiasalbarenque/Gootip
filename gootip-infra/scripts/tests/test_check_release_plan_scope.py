from __future__ import annotations

import sys
import unittest
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SCRIPTS))

import check_release_plan_scope as scope


class ReleasePlanScopeTests(unittest.TestCase):
    def test_accepts_only_phase_specific_update_actions(self):
        scope.check_plan(
            {
                "resource_changes": [
                    {
                        "address": "aws_lambda_function.gootip_auth[0]",
                        "change": {"actions": ["update"]},
                    },
                    {
                        "address": "aws_lambda_alias.core_migrations_deployment[0]",
                        "change": {"actions": ["update"]},
                    },
                ]
            },
            "prepare",
        )
        scope.check_plan(
            {
                "resource_changes": [
                    {
                        "address": "aws_lambda_alias.gootip_auth_stable[0]",
                        "change": {"actions": ["update"]},
                    }
                ]
            },
            "activate",
        )

    def test_rejects_out_of_scope_actions_deletes_and_output_changes(self):
        cases = [
            (
                "activate",
                {"resource_changes": [{"address": "aws_rds_cluster.main", "change": {"actions": ["update"]}}]},
            ),
            (
                "prepare",
                {"resource_changes": [{"address": "aws_lambda_function.gootip_auth[0]", "change": {"actions": ["delete", "create"]}}]},
            ),
            ("activate", {"resource_changes": [], "output_changes": {"api_url": {"actions": ["update"]}}}),
            (
                "prepare",
                {
                    "resource_changes": [],
                    "output_changes": {
                        "db_endpoint": {
                            "actions": ["no-op"],
                            "before": "old-endpoint",
                            "after": "new-endpoint",
                            "before_unknown": False,
                            "after_unknown": False,
                        }
                    },
                },
            ),
            (
                "prepare",
                {
                    "resource_changes": [],
                    "output_changes": {
                        "db_endpoint": {
                            "actions": ["no-op"],
                            "before": "same-endpoint",
                            "after": "same-endpoint",
                            "before_unknown": False,
                            "after_unknown": True,
                        }
                    },
                },
            ),
        ]
        for phase, plan in cases:
            with self.subTest(phase=phase), self.assertRaisesRegex(
                ValueError, "approved phase scope"
            ):
                scope.check_plan(plan, phase)

    def test_accepts_only_known_unchanged_noop_outputs(self):
        scope.check_plan(
            {
                "resource_changes": [
                    {
                        "address": "aws_lambda_alias.core_migrations_deployment[0]",
                        "change": {"actions": ["update"]},
                    }
                ],
                "output_changes": {
                    "core_migrations_deployment_alias_arn": {
                        "actions": ["no-op"],
                        "before": "private-alias-arn",
                        "after": "private-alias-arn",
                        "before_unknown": False,
                        "after_unknown": False,
                    },
                    "db_endpoint": {
                        "actions": ["no-op"],
                        "before": "private-db-endpoint",
                        "after": "private-db-endpoint",
                        "before_unknown": False,
                        "after_unknown": False,
                    },
                },
            },
            "prepare",
        )

    def test_scope_diagnostic_contains_only_resource_actions_and_output_names(self):
        plan = {
            "resource_changes": [
                {
                    "address": "aws_rds_cluster.main",
                    "change": {
                        "actions": ["update"],
                        "before": {"password": "must-not-appear"},
                        "after": {"password": "must-not-appear"},
                    },
                }
            ],
            "output_changes": {
                "api_url": {
                    "actions": ["update"],
                    "before": "https://private.example",
                    "after": "https://private.example",
                }
            },
        }
        diagnostic = scope.scope_diagnostic(plan, "prepare")
        self.assertEqual(
            diagnostic,
            {
                "phase": "prepare",
                "unexpected_resources": [
                    {
                        "address": "aws_rds_cluster.main",
                        "actions": ["update"],
                    }
                ],
                "changed_output_names": ["api_url"],
                "aws_error_code": None,
            },
        )
        self.assertNotIn("must-not-appear", str(diagnostic))
        self.assertNotIn("private.example", str(diagnostic))


if __name__ == "__main__":
    unittest.main()
