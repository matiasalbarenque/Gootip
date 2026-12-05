import sys
import unittest
from copy import deepcopy
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import verify_mocked_rollback as rollback


class MockedRollbackTests(unittest.TestCase):
    def setUp(self):
        changes = []
        for service in ("auth", "core"):
            before = {
                "name": "stable",
                "function_name": service,
                "function_version": "5",
            }
            changes.append(
                {
                    "address": f"aws_lambda_alias.gootip_{service}_stable[0]",
                    "change": {
                        "actions": ["update"],
                        "before": before,
                        "after": {**before, "function_version": "1"},
                        "after_unknown": {},
                    },
                }
            )
        self.messages = [
            {"type": "version", "terraform": "1.17.1"},
            {
                "type": "test_summary",
                "test_summary": {
                    "status": "pass",
                    "passed": 2,
                    "failed": 0,
                    "errored": 0,
                    "skipped": 0,
                },
            },
            {
                "type": "test_plan",
                "@testrun": "rollback_to_previous_stable",
                "test_plan": {"resource_changes": changes},
            },
        ]

    def test_two_known_target_updates_pass(self):
        report = rollback.verify(self.messages)
        self.assertFalse(report["live_rollback_exercised"])
        self.assertEqual(report["resource_actions"]["update"], 2)

    def test_rejects_extra_resource_or_alias_field_changes(self):
        for alteration in ("extra", "code", "unknown", "replacement"):
            messages = deepcopy(self.messages)
            plan = messages[-1]["test_plan"]
            change = plan["resource_changes"][0]["change"]
            if alteration == "extra":
                plan["resource_changes"].append(
                    {
                        "address": "aws_db_instance.main",
                        "change": {"actions": ["update"]},
                    }
                )
            elif alteration == "code":
                change["after"]["function_name"] = "different-function"
            elif alteration == "unknown":
                change["after_unknown"] = {"arn": True}
            else:
                change["actions"] = ["delete", "create"]
            with self.subTest(alteration=alteration), self.assertRaises(ValueError):
                rollback.verify(messages)

    def test_rejects_failed_skipped_or_wrong_toolchain_fixture(self):
        for kind in ("failed", "skipped", "toolchain"):
            messages = deepcopy(self.messages)
            if kind == "toolchain":
                messages[0]["terraform"] = "1.16.5"
            else:
                messages[1]["test_summary"][kind] = 1
            with self.subTest(kind=kind), self.assertRaises(ValueError):
                rollback.verify(messages)

    def test_synthetic_terraform_diagnostic_is_visible_before_generic_summary_failure(
        self,
    ):
        messages = [
            {
                "type": "diagnostic",
                "diagnostic": {
                    "severity": "error",
                    "summary": "Error in function call",
                    "detail": "filebase64sha256: ../gootip-db-config/lambda.zip is missing",
                },
            }
        ]
        with self.assertRaisesRegex(ValueError, "gootip-db-config/lambda.zip"):
            rollback.verify(messages)
