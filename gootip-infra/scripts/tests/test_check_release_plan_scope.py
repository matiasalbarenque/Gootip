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

    def test_accepts_only_the_specified_oauth_origin_and_audience_cutover(self):
        cors = {
            "allow_credentials": True,
            "allow_headers": ["authorization", "content-type"],
            "allow_methods": [
                "DELETE",
                "GET",
                "HEAD",
                "OPTIONS",
                "PATCH",
                "POST",
                "PUT",
            ],
            "expose_headers": [],
            "max_age": 0,
        }
        before_cors = {**cors, "allow_origins": ["http://localhost:3000"]}
        after_cors = {**cors, "allow_origins": ["https://local.gootip:3001"]}
        scope.check_plan(
            {
                "resource_changes": [
                    {
                        "address": "aws_apigatewayv2_api.main[0]",
                        "change": {
                            "actions": ["update"],
                            "before": {
                                "name": "gootip-auth-dev",
                                "cors_configuration": [before_cors],
                            },
                            "after": {
                                "name": "gootip-auth-dev",
                                "cors_configuration": [after_cors],
                            },
                        },
                    },
                    {
                        "address": "aws_apigatewayv2_authorizer.jwt[0]",
                        "change": {
                            "actions": ["update"],
                            "before": {
                                "name": "gootip-jwt-dev",
                                "jwt_configuration": [
                                    {
                                        "issuer": "https://auth.example",
                                        "audience": ["gootip-auth-dev"],
                                    }
                                ],
                            },
                            "after": {
                                "name": "gootip-jwt-dev",
                                "jwt_configuration": [
                                    {
                                        "issuer": "https://auth.example",
                                        "audience": ["urn:gootip:core:dev"],
                                    }
                                ],
                            },
                        },
                    },
                ]
            },
            "prepare",
        )

    def test_rejects_unrelated_api_or_authorizer_configuration_changes(self):
        api_change = {
            "address": "aws_apigatewayv2_api.main[0]",
            "change": {
                "actions": ["update"],
                "before": {
                    "cors_configuration": [
                        {
                            "allow_origins": ["http://localhost:3000"],
                            "allow_methods": ["GET"],
                        }
                    ]
                },
                "after": {
                    "cors_configuration": [
                        {
                            "allow_origins": ["https://local.gootip:3001"],
                            "allow_methods": ["POST"],
                        }
                    ]
                },
            },
        }
        authorizer_change = {
            "address": "aws_apigatewayv2_authorizer.jwt[0]",
            "change": {
                "actions": ["update"],
                "before": {
                    "jwt_configuration": [
                        {
                            "issuer": "https://old.example",
                            "audience": ["gootip-auth-dev"],
                        }
                    ]
                },
                "after": {
                    "jwt_configuration": [
                        {
                            "issuer": "https://new.example",
                            "audience": ["urn:gootip:core:dev"],
                        }
                    ]
                },
            },
        }
        for change in (api_change, authorizer_change):
            with (
                self.subTest(address=change["address"]),
                self.assertRaisesRegex(ValueError, "approved phase scope"),
            ):
                scope.check_plan({"resource_changes": [change]}, "prepare")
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
                {
                    "resource_changes": [
                        {
                            "address": "aws_rds_cluster.main",
                            "change": {"actions": ["update"]},
                        }
                    ]
                },
            ),
            (
                "prepare",
                {
                    "resource_changes": [
                        {
                            "address": "aws_lambda_function.gootip_auth[0]",
                            "change": {"actions": ["delete", "create"]},
                        }
                    ]
                },
            ),
            (
                "activate",
                {
                    "resource_changes": [],
                    "output_changes": {"api_url": {"actions": ["update"]}},
                },
            ),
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
            with (
                self.subTest(phase=phase),
                self.assertRaisesRegex(ValueError, "approved phase scope"),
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
