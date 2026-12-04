from __future__ import annotations

import sys
import unittest
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SCRIPTS))

from analyze_private_plan_outputs import summarize_plan


class PrivatePlanOutputTests(unittest.TestCase):
    def test_expected_prepare_output_change_is_identified_without_values(self):
        plan = {
            "resource_changes": [
                {
                    "address": "aws_lambda_function.gootip_auth[0]",
                    "change": {"actions": ["update"]},
                }
            ],
            "configuration": {
                "root_module": {
                    "outputs": {
                        "auth_name": {
                            "expression": {
                                "references": [
                                    "aws_lambda_function.gootip_auth[0].function_name"
                                ]
                            }
                        }
                    }
                }
            },
            "output_changes": {
                "auth_name": {
                    "before": "private-old-name",
                    "after": None,
                    "before_unknown": False,
                    "after_unknown": True,
                    "before_sensitive": False,
                    "after_sensitive": False,
                    "actions": ["update"],
                }
            },
        }
        summary = summarize_plan(plan, "prepare")
        self.assertIn("prior value known", summary)
        self.assertIn("proposed value unknown until apply", summary)
        self.assertIn("value comparison unavailable", summary)
        self.assertIn("EXPECTED PREPARE CONSEQUENCE", summary)
        self.assertNotIn("private-old-name", summary)

    def test_known_rds_output_change_without_prepare_action_is_flagged(self):
        plan = {
            "resource_changes": [
                {
                    "address": "aws_db_instance.main",
                    "change": {"actions": ["no-op"]},
                }
            ],
            "configuration": {
                "root_module": {
                    "outputs": {
                        "db_endpoint": {
                            "expression": {
                                "references": ["aws_db_instance.main.address"]
                            }
                        }
                    }
                }
            },
            "output_changes": {
                "db_endpoint": {
                    "before": "private-old-endpoint",
                    "after": "private-new-endpoint",
                    "before_unknown": False,
                    "after_unknown": False,
                    "before_sensitive": False,
                    "after_sensitive": False,
                    "actions": ["update"],
                }
            },
        }
        summary = summarize_plan(plan, "prepare")
        self.assertIn("prior value known", summary)
        self.assertIn("proposed value known", summary)
        self.assertIn("prior and proposed values differ", summary)
        self.assertIn("UNEXPLAINED BY PREPARE", summary)
        self.assertNotIn("private-old-endpoint", summary)
        self.assertNotIn("private-new-endpoint", summary)

    def test_out_of_scope_resource_action_is_flagged(self):
        plan = {
            "resource_changes": [
                {
                    "address": "aws_db_instance.main",
                    "change": {"actions": ["update"]},
                }
            ],
            "configuration": {
                "root_module": {
                    "outputs": {
                        "db_endpoint": {
                            "expression": {
                                "references": ["aws_db_instance.main.address"]
                            }
                        }
                    }
                }
            },
            "output_changes": {
                "db_endpoint": {
                    "before": "old",
                    "after": "new",
                    "before_unknown": False,
                    "after_unknown": False,
                }
            },
        }
        self.assertIn(
            "CONTRADICTS PRESERVATION",
            summarize_plan(plan, "prepare"),
        )

    def test_sensitive_values_are_always_withheld(self):
        plan = {
            "resource_changes": [],
            "configuration": {"root_module": {"outputs": {}}},
            "output_changes": {
                "token": {
                    "before": "secret-before",
                    "after": "secret-after",
                    "before_sensitive": True,
                    "after_sensitive": True,
                    "after_unknown": False,
                }
            },
        }
        summary = summarize_plan(plan, "prepare")
        self.assertIn("sensitive value withheld", summary)
        self.assertNotIn("secret-before", summary)
        self.assertNotIn("secret-after", summary)


if __name__ == "__main__":
    unittest.main()
