from __future__ import annotations

import sys
import unittest
from pathlib import Path
from unittest.mock import patch

SCRIPTS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SCRIPTS))

import publish_release_artifacts as publisher
import verify_release_state as state


class VerifyReleaseStateTests(unittest.TestCase):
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
                "artifacts": {
                    "api": {"sha256": details["api_artifact_sha256"]}
                }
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
                        "254234664925:function:gootip-auth-dev:1/invocations",
                        "IntegrationType": "AWS_PROXY",
                        "PayloadFormatVersion": "2.0",
                    },
                    {
                        "IntegrationUri": "arn:aws:apigateway:us-east-2:lambda:path/"
                        "2015-03-31/functions/arn:aws:lambda:us-east-2:"
                        "254234664925:function:gootip-core-dev:1/invocations",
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
        with self.assertRaisesRegex(state.ReleaseStateError, "does not match"):
            state.verify_expected_aliases(
                {"auth": "2", "core": "1"}, self.candidate
            )


if __name__ == "__main__":
    unittest.main()
