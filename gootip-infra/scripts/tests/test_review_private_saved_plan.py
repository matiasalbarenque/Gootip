from __future__ import annotations

import hashlib
import json
import subprocess
import sys
import tempfile
import unittest
from argparse import Namespace
from contextlib import redirect_stderr
from datetime import UTC, datetime, timedelta
from io import StringIO
from pathlib import Path
from unittest import mock

SCRIPTS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SCRIPTS))

import review_private_saved_plan as private_plan

EXPECTED = Namespace(
    run_id="47423010754",
    plan_name="spec11-prepare-9339b67-1",
    commit="9339b674d199749afe303ce158ae393e12623ef5",
    candidate_key="releases/dev/candidates/9339b674d199749afe303ce158ae393e12623ef5/47422236929/67b681c9b2f70fc00182d44cec42013b31f07cd276d60c0f5843ee5044705ea2.json",
    candidate_version="RhLZii_o6pM2U2cfkvFUWQBXiO3Db5I6",
    candidate_sha256="67b681c9b2f70fc00182d44cec42013b31f07cd276d60c0f5843ee5044705ea2",
)


def review_arguments(repo: str) -> list[str]:
    return [
        "review",
        "--run-id",
        EXPECTED.run_id,
        "--plan-name",
        EXPECTED.plan_name,
        "--commit",
        EXPECTED.commit,
        "--candidate-key",
        EXPECTED.candidate_key,
        "--candidate-version",
        EXPECTED.candidate_version,
        "--candidate-sha256",
        EXPECTED.candidate_sha256,
        "--repo-root",
        repo,
    ]


class PrivateSavedPlanReviewTests(unittest.TestCase):
    def test_binary_inspection_uses_the_initialized_application_root(self):
        plan = {"terraform_version": "1.17.1"}
        now = datetime.now(UTC)
        with tempfile.TemporaryDirectory() as directory:
            repo = Path(directory)
            (repo / "gootip-infra").mkdir()
            lock = repo / "gootip-infra/.terraform.lock.hcl"
            lock.write_text("provider lock fixture")
            record = {
                "configuration_sha256": "configuration",
                "provider_lock_sha256": private_plan.sha256(lock),
                "created_at": now.isoformat(),
                "expires_at": (now + timedelta(hours=1)).isoformat(),
                "terraform_version": "1.17.1",
            }

            def read_object(key, destination):
                if destination.name == "terraform.tfplan":
                    destination.write_bytes(b"private plan")
                else:
                    destination.write_text(
                        json.dumps(
                            record if destination.name == "plan-record.json" else plan
                        )
                    )
                return "version", "a" * 64

            with (
                mock.patch.object(
                    sys,
                    "argv",
                    review_arguments(str(repo)),
                ),
                mock.patch.object(
                    private_plan, "read_exact_object", side_effect=read_object
                ),
                mock.patch.object(private_plan, "verify_artifact_links"),
                mock.patch.object(
                    private_plan.review,
                    "configuration_sha256",
                    return_value="configuration",
                ),
                mock.patch.object(private_plan.review, "verify_plan"),
                mock.patch.object(
                    private_plan, "safe_summary", return_value="review complete"
                ),
                mock.patch.object(
                    private_plan.subprocess,
                    "run",
                    return_value=subprocess.CompletedProcess([], 0, json.dumps(plan)),
                ) as run,
                mock.patch("builtins.print"),
            ):
                self.assertEqual(private_plan.main(), 0)
            self.assertEqual(run.call_args.args[0][:3], ["terraform", "show", "-json"])
            self.assertEqual(
                run.call_args.kwargs["cwd"], repo.resolve() / "gootip-infra"
            )

    def test_activation_review_accepts_main_plan_commit_and_candidate_commit(self):
        plan_commit = "8" * 40
        candidate_commit = "9" * 40
        candidate_sha = "a" * 64
        candidate_key = (
            f"releases/dev/candidates/{candidate_commit}/53007481585/"
            f"{candidate_sha}.json"
        )
        args = [
            "review",
            "--run-id",
            "53030769570",
            "--plan-name",
            "cms05-review-53007481585",
            "--phase",
            "activate",
            "--commit",
            plan_commit,
            "--candidate-key",
            candidate_key,
            "--candidate-version",
            "XnLx3uTu41z7pUKhIBzYwzwvfTTEEAfj",
            "--candidate-sha256",
            candidate_sha,
            "--repo-root",
            ".",
        ]
        plan = {"terraform_version": "1.17.1"}
        now = datetime.now(UTC)
        with tempfile.TemporaryDirectory() as directory:
            repo = Path(directory)
            args[args.index("--repo-root") + 1] = str(repo)
            (repo / "gootip-infra").mkdir()
            lock = repo / "gootip-infra/.terraform.lock.hcl"
            lock.write_text("provider lock fixture")
            record = {
                "configuration_sha256": "configuration",
                "provider_lock_sha256": private_plan.sha256(lock),
                "created_at": now.isoformat(),
                "expires_at": (now + timedelta(hours=1)).isoformat(),
                "terraform_version": "1.17.1",
            }

            def read_object(key, destination):
                if destination.name == "terraform.tfplan":
                    destination.write_bytes(b"private plan")
                else:
                    destination.write_text(
                        json.dumps(
                            record if destination.name == "plan-record.json" else plan
                        )
                    )
                return "version", "a" * 64

            with (
                mock.patch.object(sys, "argv", args),
                mock.patch.object(
                    private_plan, "read_exact_object", side_effect=read_object
                ),
                mock.patch.object(private_plan, "verify_artifact_links"),
                mock.patch.object(
                    private_plan.review,
                    "configuration_sha256",
                    return_value="configuration",
                ),
                mock.patch.object(private_plan.review, "verify_plan"),
                mock.patch.object(
                    private_plan, "safe_summary", return_value="review complete"
                ),
                mock.patch.object(
                    private_plan.subprocess,
                    "run",
                    return_value=subprocess.CompletedProcess([], 0, json.dumps(plan)),
                ),
                mock.patch("builtins.print"),
            ):
                self.assertEqual(private_plan.main(), 0)

    def test_prepare_review_rejects_candidate_commit_different_from_plan_commit(self):
        args = review_arguments(".")
        args[args.index(EXPECTED.commit)] = "8" * 40
        with (
            mock.patch.object(sys, "argv", args),
            mock.patch("builtins.print"),
            redirect_stderr(StringIO()),
            self.assertRaises(SystemExit),
        ):
            private_plan.main()

    def test_current_object_read_uses_getobject_and_retains_version_and_hash(self):
        with tempfile.TemporaryDirectory() as directory:
            destination = Path(directory) / "terraform.tfplan"
            content = b"private plan bytes"
            destination.write_bytes(content)
            with mock.patch.object(
                private_plan.subprocess,
                "run",
                side_effect=[
                    subprocess.CompletedProcess(
                        [],
                        0,
                        json.dumps(
                            {"VersionId": "v1", "ServerSideEncryption": "AES256"}
                        ),
                    ),
                    subprocess.CompletedProcess([], 0, json.dumps({"VersionId": "v1"})),
                ],
            ) as run:
                version, digest = private_plan.read_exact_object(
                    "plans/test", destination
                )

            self.assertEqual(version, "v1")
            self.assertEqual(digest, hashlib.sha256(content).hexdigest())
            self.assertEqual(run.call_args_list[0].args[0][2], "head-object")
            command = run.call_args_list[1].args[0]
            self.assertEqual(command[2], "get-object")
            self.assertNotIn("--version-id", command)
            self.assertIn(str(destination), command)

    def test_current_object_read_rejects_version_changed_after_head(self):
        with (
            mock.patch.object(
                private_plan.subprocess,
                "run",
                side_effect=[
                    subprocess.CompletedProcess(
                        [],
                        0,
                        json.dumps(
                            {"VersionId": "v1", "ServerSideEncryption": "AES256"}
                        ),
                    ),
                    subprocess.CompletedProcess([], 0, json.dumps({"VersionId": "v2"})),
                ],
            ),
            self.assertRaisesRegex(ValueError, "VersionId mismatch"),
        ):
            private_plan.read_exact_object("plans/test", Path("unused"))

    def test_aws_failure_reports_only_error_code_without_private_details(self):
        stderr = StringIO()
        failure = subprocess.CalledProcessError(
            254,
            ["aws", "s3api", "get-object"],
            stderr=(
                "An error occurred (AccessDenied) when calling the GetObject operation: "
                "private secret details"
            ),
        )
        with (
            mock.patch.object(
                sys,
                "argv",
                review_arguments("."),
            ),
            mock.patch.object(private_plan, "read_exact_object", side_effect=failure),
            redirect_stderr(stderr),
        ):
            self.assertEqual(private_plan.main(), 1)
        self.assertIn("read binary", stderr.getvalue())
        self.assertIn("sanitized AWS error code: AccessDenied", stderr.getvalue())
        self.assertNotIn("private secret details", stderr.getvalue())

    def test_review_record_must_bind_exact_plan_and_json_versions_and_hashes(self):
        record = {
            "plan_id": f"{EXPECTED.plan_name}-{EXPECTED.run_id}",
            "phase": "prepare",
            "commit_sha": "9339b674d199749afe303ce158ae393e12623ef5",
            "plan_object_key": "plans/x/prepare/terraform.tfplan",
            "plan_object_version": "binary-version",
            "plan_sha256": "a" * 64,
            "plan_json_object_key": "plans/x/prepare/terraform-plan.json",
            "plan_json_object_version": "json-version",
            "plan_json_sha256": "b" * 64,
            "candidate_record_key": (
                "releases/dev/candidates/9339b674d199749afe303ce158ae393e12623ef5/"
                "47422236929/67b681c9b2f70fc00182d44cec42013b31f07cd276d60c0f5843ee5044705ea2.json"
            ),
            "candidate_record_version": "RhLZii_o6pM2U2cfkvFUWQBXiO3Db5I6",
            "candidate_record_sha256": "67b681c9b2f70fc00182d44cec42013b31f07cd276d60c0f5843ee5044705ea2",
        }
        private_plan.verify_artifact_links(
            record,
            "plans/x/prepare/terraform.tfplan",
            "binary-version",
            "a" * 64,
            "plans/x/prepare/terraform-plan.json",
            "json-version",
            "b" * 64,
            EXPECTED,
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
                EXPECTED,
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
        self.assertIn("Application functions unchanged", summary)

    def summary_record(self) -> dict:
        return {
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
        }

    def summary_proofs(self) -> dict:
        return {
            "binary": ("binary-version", "a" * 64),
            "json": ("json-version", "b" * 64),
            "record": ("record-version", "c" * 64),
        }

    def stable_plan(self, core_change: dict) -> dict:
        stable = {
            "actions": ["no-op"],
            "before": {"version": "1"},
            "after": {"version": "1"},
        }
        return {
            "resource_changes": [
                {"address": "aws_lambda_function.gootip_auth[0]", "change": stable},
                {"address": "aws_lambda_function.gootip_core[0]", "change": core_change},
                {
                    "address": "aws_lambda_alias.gootip_auth_stable[0]",
                    "change": stable,
                },
                {
                    "address": "aws_lambda_alias.gootip_core_stable[0]",
                    "change": stable,
                },
            ]
        }

    def test_application_code_publication_is_allowed_when_stable_aliases_are_pinned(
        self,
    ):
        summary = private_plan.safe_summary(
            self.stable_plan(
                {
                    "actions": ["update"],
                    "before": {
                        "environment": {"variables": {"FLAG": "false"}},
                        "source_code_hash": "old-hash",
                        "version": "1",
                    },
                    "after": {
                        "environment": {"variables": {"FLAG": "false"}},
                        "source_code_hash": "new-hash",
                        "version": "2",
                    },
                }
            ),
            self.summary_record(),
            self.summary_proofs(),
        )
        self.assertIn("Application code publication only", summary)
        self.assertIn("`source_code_hash`, `version`", summary)
        self.assertIn("Stable aliases unchanged", summary)

    def test_application_configuration_change_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "exceeds code publication"):
            private_plan.safe_summary(
                self.stable_plan(
                    {
                        "actions": ["update"],
                        "before": {
                            "environment": {"variables": {"FLAG": "false"}},
                            "source_code_hash": "old-hash",
                        },
                        "after": {
                            "environment": {"variables": {"FLAG": "true"}},
                            "source_code_hash": "new-hash",
                        },
                    }
                ),
                self.summary_record(),
                self.summary_proofs(),
            )

    def test_application_update_requires_source_code_publication(self):
        with self.assertRaisesRegex(ValueError, "exceeds code publication"):
            private_plan.safe_summary(
                self.stable_plan(
                    {
                        "actions": ["update"],
                        "before": {"description": "old"},
                        "after": {"description": "new"},
                    }
                ),
                self.summary_record(),
                self.summary_proofs(),
            )

    def test_stable_alias_change_is_rejected(self):
        plan = self.stable_plan(
            {
                "actions": ["no-op"],
                "before": {"version": "1"},
                "after": {"version": "1"},
            }
        )
        plan["resource_changes"][3]["change"] = {
            "actions": ["update"],
            "before": {"function_version": "1"},
            "after": {"function_version": "2"},
        }
        with self.assertRaisesRegex(ValueError, "stable alias preservation"):
            private_plan.safe_summary(
                plan, self.summary_record(), self.summary_proofs()
            )

    def test_activation_summary_allows_only_stable_alias_version_updates(self):
        plan = self.stable_plan(
            {
                "actions": ["no-op"],
                "before": {"version": "2"},
                "after": {"version": "2"},
            }
        )
        plan["resource_changes"][3]["change"] = {
            "actions": ["update"],
            "before": {"function_version": "1"},
            "after": {"function_version": "2"},
        }
        summary = private_plan.safe_summary(
            plan, self.summary_record(), self.summary_proofs(), phase="activate"
        )
        self.assertIn("Stable alias activation", summary)
        self.assertIn(
            "`aws_lambda_alias.gootip_core_stable[0]` update "
            "(modified fields: `function_version`)",
            summary,
        )
        self.assertIn(
            "`aws_lambda_alias.gootip_auth_stable[0]` unchanged", summary
        )
        self.assertIn("Application functions unchanged", summary)

    def test_activation_summary_rejects_application_or_non_alias_changes(self):
        plan = self.stable_plan(
            {
                "actions": ["no-op"],
                "before": {"version": "2"},
                "after": {"version": "2"},
            }
        )
        plan["resource_changes"][3]["change"] = {
            "actions": ["update"],
            "before": {"function_version": "1"},
            "after": {"function_version": "2"},
        }
        changed_application = {
            **plan,
            "resource_changes": [
                *plan["resource_changes"][:1],
                {
                    "address": "aws_lambda_function.gootip_auth[0]",
                    "change": {
                        "actions": ["update"],
                        "before": {"version": "1"},
                        "after": {"version": "2"},
                    },
                },
                *plan["resource_changes"][2:],
            ],
        }
        with self.assertRaisesRegex(ValueError, "exceeds stable alias scope"):
            private_plan.safe_summary(
                changed_application,
                self.summary_record(),
                self.summary_proofs(),
                phase="activate",
            )
        changed_alias = {
            **plan,
            "resource_changes": [
                *plan["resource_changes"][:3],
                {
                    "address": "aws_lambda_alias.gootip_core_stable[0]",
                    "change": {
                        "actions": ["update"],
                        "before": {"function_version": "1", "description": "old"},
                        "after": {"function_version": "2", "description": "new"},
                    },
                },
            ],
        }
        with self.assertRaisesRegex(ValueError, "exceeds version update"):
            private_plan.safe_summary(
                changed_alias,
                self.summary_record(),
                self.summary_proofs(),
                phase="activate",
            )

    def test_review_record_phase_must_match_requested_phase(self):
        record = {
            "plan_id": f"{EXPECTED.plan_name}-{EXPECTED.run_id}",
            "phase": "prepare",
            "commit_sha": EXPECTED.commit,
            "plan_object_key": "plans/x/prepare/terraform.tfplan",
            "plan_object_version": "binary-version",
            "plan_sha256": "a" * 64,
            "plan_json_object_key": "plans/x/prepare/terraform-plan.json",
            "plan_json_object_version": "json-version",
            "plan_json_sha256": "b" * 64,
            "candidate_record_key": EXPECTED.candidate_key,
            "candidate_record_version": EXPECTED.candidate_version,
            "candidate_record_sha256": EXPECTED.candidate_sha256,
        }
        activation_expected = Namespace(**vars(EXPECTED), phase="activate")
        with self.assertRaisesRegex(ValueError, "does not match"):
            private_plan.verify_artifact_links(
                record,
                "plans/x/prepare/terraform.tfplan",
                "binary-version",
                "a" * 64,
                "plans/x/prepare/terraform-plan.json",
                "json-version",
                "b" * 64,
                activation_expected,
            )


if __name__ == "__main__":
    unittest.main()
