from __future__ import annotations

import hashlib
import json
import subprocess
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

SCRIPTS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SCRIPTS))

import publish_release_artifacts as publisher
import verify_release_state as state


class ActivePointerS3:
    def __init__(self, keys=None, body=None, list_error=None, get_error=None):
        self.keys = keys or []
        self.body = body
        self.list_error = list_error
        self.get_error = get_error

    def list_keys(self, bucket, prefix):
        if self.list_error:
            raise self.list_error
        return [key for key in self.keys if key.startswith(prefix)]

    def get_object(self, bucket, key, path, version_id=None):
        if self.get_error:
            raise self.get_error
        path.write_bytes(self.body)
        return {"VersionId": "active-version", "ETag": '"active-etag"'}


class VerifyReleaseStateTests(unittest.TestCase):
    def test_denied_aws_read_reports_operation_and_code_without_private_details(self):
        result = subprocess.CompletedProcess(
            [],
            254,
            "",
            "An error occurred (AccessDenied) when calling the GetAlias operation: private details",
        )
        with (
            patch.object(state.subprocess, "run", return_value=result),
            self.assertRaises(state.ReleaseStateError) as caught,
        ):
            state.aws_json(
                ["lambda", "get-alias", "--function-name", "private-function"]
            )
        self.assertIn("lambda get-alias", str(caught.exception))
        self.assertIn("sanitized AWS error code: AccessDenied", str(caught.exception))
        self.assertNotIn("private details", str(caught.exception))
        self.assertNotIn("private-function", str(caught.exception))

    def test_unrecognized_aws_failure_still_fails_closed_without_raw_stderr(self):
        result = subprocess.CompletedProcess([], 1, "", "private non-AWS failure")
        with (
            patch.object(state.subprocess, "run", return_value=result),
            self.assertRaises(state.ReleaseStateError) as caught,
        ):
            state.aws_json(["lambda", "get-function-configuration"])
        self.assertIn("sanitized AWS error code: unavailable", str(caught.exception))
        self.assertNotIn("private non-AWS failure", str(caught.exception))

    def setUp(self):
        self.baseline, self.baseline_sha = publisher.read_adopted_baseline()
        self.candidate = {
            "record_type": "candidate_release",
            "adopted_baseline_sha256": self.baseline_sha,
            "previous_active_record_version_id": None,
            "previous_active_record_etag": None,
            "previous_active_record_sha256": None,
        }
        for service, details in self.baseline["services"].items():
            self.candidate.setdefault("services", {})[service] = {
                "artifacts": {"api": {"sha256": details["api_artifact_sha256"]}}
            }
        self.aliases = {
            service: {
                "version": details["stable_version"],
                "code_sha256": details["api_artifact_sha256"],
            }
            for service, details in self.baseline["services"].items()
        }

    @patch("verify_release_state.alias_snapshot")
    def test_initial_baseline_is_verified_without_active_json(self, read_alias):
        read_alias.side_effect = self.aliases.__getitem__
        s3 = ActivePointerS3(keys=["releases/dev/active.json.unrelated"])
        with patch.object(state.publisher, "AwsCliS3", return_value=s3):
            active, version_id, etag, digest = state.read_active_pointer()
        self.assertEqual((active, version_id, etag, digest), (None, None, None, None))

        evidence = state.verify_candidate_precondition(
            self.candidate,
            self.baseline,
            self.baseline_sha,
            None,
            None,
            None,
            None,
        )

        self.assertEqual(evidence["stable_aliases"], self.aliases)
        self.assertIsNone(evidence["active_record_version_id"])

    @patch("verify_release_state.alias_snapshot")
    def test_snapshot_retains_exact_stable_alias_versions_and_hashes(
        self, read_alias
    ):
        read_alias.side_effect = self.aliases.__getitem__
        self.assertEqual(
            state.snapshot_stable_aliases(),
            {"stable_aliases": self.aliases},
        )

    def test_present_active_pointer_is_read_and_validated(self):
        active = {
            "schema_version": 1,
            "record_type": "active_release",
            "commit_sha": "a" * 40,
            "environment": "dev",
            "aws_account_id": state.ACCOUNT_ID,
            "region": "us-east-2",
            "workflow_run_id": "123",
            "workflow_run_url": "https://github.com/example/repo/actions/runs/123",
            "toolchain": {"provider_lock_sha256": "b" * 64},
            "terraform_configuration_sha256": "c" * 64,
            "services": {
                service: {
                    "input_fingerprint_sha256": "d" * 64,
                    "function_version": "1",
                    "artifacts": {
                        artifact: {
                            "sha256": "e" * 64,
                            "s3_key": f"releases/dev/{service}/{artifact}.zip",
                            "s3_version_id": "artifact-version",
                        }
                        for artifact in ("api", "migration")
                    },
                }
                for service in ("auth", "core")
            },
            "layer": {
                "sha256": "f" * 64,
                "s3_key": "releases/dev/layer.zip",
                "s3_version_id": "layer-version",
            },
        }
        body = json.dumps(active).encode()
        s3 = ActivePointerS3(keys=[state.ACTIVE_KEY], body=body)
        with patch.object(state.publisher, "AwsCliS3", return_value=s3):
            result = state.read_active_pointer()

        self.assertEqual(result[0]["record_type"], "active_release")
        self.assertEqual(
            result[1:],
            ("active-version", '"active-etag"', hashlib.sha256(body).hexdigest()),
        )

    def test_active_pointer_access_denied_fails_closed(self):
        denied_clients = (
            ActivePointerS3(list_error=RuntimeError("AccessDenied")),
            ActivePointerS3(
                keys=[state.ACTIVE_KEY],
                get_error=RuntimeError("AccessDenied"),
            ),
        )
        for s3 in denied_clients:
            with (
                patch.object(state.publisher, "AwsCliS3", return_value=s3),
                self.assertRaisesRegex(
                    state.ReleaseStateError, "could not be read or validated"
                ),
            ):
                state.read_active_pointer()

    def test_pointer_precondition_checks_previous_pointer_without_live_aliases(self):
        candidate = {
            **self.candidate,
            "previous_active_record_version_id": "old-version",
            "previous_active_record_etag": '"old-etag"',
            "previous_active_record_sha256": "a" * 64,
        }
        result = state.verify_active_pointer_precondition(
            candidate,
            self.baseline,
            self.baseline_sha,
            {"record_type": "active_release"},
            "old-version",
            '"old-etag"',
            "a" * 64,
        )
        self.assertEqual(result["active_record_version_id"], "old-version")
        self.assertEqual(result["active_record_etag"], '"old-etag"')
        self.assertEqual(result["baseline_sha256"], self.baseline_sha)
        with self.assertRaisesRegex(state.ReleaseStateError, "stale active pointer"):
            state.verify_active_pointer_precondition(
                candidate,
                self.baseline,
                self.baseline_sha,
                {"record_type": "active_release"},
                "new-version",
                '"new-etag"',
                "b" * 64,
            )
        with self.assertRaisesRegex(state.ReleaseStateError, "different active pointer"):
            state.verify_active_pointer_precondition(
                candidate,
                self.baseline,
                self.baseline_sha,
                None,
                None,
                None,
                None,
            )
        with self.assertRaisesRegex(state.ReleaseStateError, "different adopted baseline"):
            state.verify_active_pointer_precondition(
                candidate,
                self.baseline,
                "other-baseline",
                {"record_type": "active_release"},
                "old-version",
                '"old-etag"',
                "a" * 64,
            )
        no_pointer = {
            **self.candidate,
            "previous_active_record_version_id": None,
            "previous_active_record_etag": None,
            "previous_active_record_sha256": None,
        }
        self.assertIsNone(
            state.verify_active_pointer_precondition(
                no_pointer,
                self.baseline,
                self.baseline_sha,
                None,
                None,
                None,
                None,
            )["active_record_version_id"]
        )

    @patch("verify_release_state.alias_snapshot")
    def test_pointer_mismatch_and_alias_drift_fail_closed(self, read_alias):
        active = {
            "services": {
                service: {
                    "function_version": "7",
                    "artifacts": {"api": {"sha256": "d" * 64}},
                }
                for service in ("auth", "core")
            }
        }
        candidate = {
            **self.candidate,
            "previous_active_record_version_id": "old-version",
            "previous_active_record_etag": '"old-etag"',
            "previous_active_record_sha256": "a" * 64,
        }
        with self.assertRaisesRegex(state.ReleaseStateError, "stale active pointer"):
            state.verify_candidate_precondition(
                candidate,
                self.baseline,
                self.baseline_sha,
                active,
                "new-version",
                '"new-etag"',
                "b" * 64,
            )

        read_alias.side_effect = lambda service: {
            "version": "9",
            "code_sha256": "e" * 64,
        }
        with self.assertRaisesRegex(state.ReleaseStateError, "differ"):
            state.verify_candidate_precondition(
                self.candidate,
                self.baseline,
                self.baseline_sha,
                None,
                None,
                None,
                None,
            )

    @patch("verify_release_state.alias_snapshot")
    @patch("verify_release_state.aws_json")
    def test_expected_activation_target_requires_exact_version_and_hash(
        self, read_aws, read_alias
    ):
        read_alias.side_effect = self.aliases.__getitem__
        read_aws.side_effect = [
            {"ApiId": "nzdgsp46z3", "Name": "gootip-auth-dev"},
            {
                "Items": [
                    {
                        "IntegrationUri": "arn:aws:apigateway:us-east-2:lambda:path/"
                        "2015-03-31/functions/arn:aws:lambda:us-east-2:"
                        "254234664925:function:gootip-auth-dev:stable/invocations",
                        "IntegrationType": "AWS_PROXY",
                        "PayloadFormatVersion": "2.0",
                    },
                    {
                        "IntegrationUri": "arn:aws:apigateway:us-east-2:lambda:path/"
                        "2015-03-31/functions/arn:aws:lambda:us-east-2:"
                        "254234664925:function:gootip-core-dev:stable/invocations",
                        "IntegrationType": "AWS_PROXY",
                        "PayloadFormatVersion": "2.0",
                    },
                ]
            },
        ]
        verified = state.verify_expected_aliases(
            {"auth": "1", "core": "1"}, self.candidate
        )
        self.assertEqual(verified["stable_aliases"], self.aliases)
        self.assertEqual(verified["api_id"], "nzdgsp46z3")
        # The Terraform integration must follow stable, never bypass it via a version.
        for qualifier in ("1", "stable-other"):
            read_aws.side_effect = [
                {"Name": "gootip-auth-dev"},
                {"Items": [{
                    "IntegrationUri": f"arn:aws:apigateway:us-east-2:lambda:path/2015-03-31/functions/arn:aws:lambda:us-east-2:254234664925:function:gootip-{service}-dev:{qualifier}/invocations",
                    "IntegrationType": "AWS_PROXY", "PayloadFormatVersion": "2.0",
                } for service in ("auth", "core")]},
            ]
            with self.subTest(qualifier=qualifier), self.assertRaisesRegex(state.ReleaseStateError, "stable alias"):
                state.verify_expected_aliases({"auth": "1", "core": "1"}, self.candidate)
        with self.assertRaisesRegex(state.ReleaseStateError, "does not match"):
            state.verify_expected_aliases({"auth": "2", "core": "1"}, self.candidate)


if __name__ == "__main__":
    unittest.main()
