from __future__ import annotations

import base64
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

SCRIPTS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SCRIPTS))
sys.path.insert(0, str(SCRIPTS / "tests"))

import publish_release_artifacts as publisher
from test_publish_release_artifacts import FakeS3, make_candidate


class AdoptedBaselineTests(unittest.TestCase):
    def test_committed_baseline_records_adopted_stable_versions_and_hashes(self):
        baseline, digest = publisher.read_adopted_baseline()

        self.assertEqual(baseline["record_type"], "adopted_baseline")
        self.assertEqual(set(baseline["services"]), {"auth", "core"})
        self.assertEqual(
            {service: details["stable_version"] for service, details in baseline["services"].items()},
            {"auth": "1", "core": "1"},
        )
        self.assertEqual(len(digest), 64)

    def test_candidate_retains_initial_stable_version_when_api_bytes_match(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            candidate = make_candidate(root, "a" * 40, "101")
            service_api = candidate["services"]["auth"]["artifacts"]["api"]
            api_sha = service_api["sha256"]
            baseline = {
                "schema_version": 1,
                "record_type": "adopted_baseline",
                "environment": "dev",
                "aws_account_id": "123456789012",
                "region": "us-east-2",
                "api_origin": "https://example.execute-api.us-east-2.amazonaws.com",
                "services": {
                    service: {
                        "function_name": f"gootip-{service}-dev",
                        "stable_version": "1",
                        "code_sha256_base64": base64.b64encode(
                            bytes.fromhex(
                                candidate["services"][service]["artifacts"]["api"]["sha256"]
                            )
                        ).decode(),
                        "api_artifact_sha256": candidate["services"][service]["artifacts"]["api"]["sha256"],
                    }
                    for service in ("auth", "core")
                },
            }
            s3 = FakeS3()
            candidate_file = root / "candidate.json"
            candidate_file.write_text(json.dumps(candidate))
            validated = publisher.validate_candidate(candidate_file, root, "a" * 40, "101")

            with patch.object(
                publisher,
                "read_adopted_baseline",
                return_value=(baseline, "f" * 64),
            ):
                published, _, _, _ = publisher.publish_candidate(
                    validated, root, s3, "bucket", "123456789012", "example/Gootip"
                )

            self.assertEqual(published["adopted_baseline_sha256"], "f" * 64)
            self.assertEqual(published["services"]["auth"]["function_version"], "1")
            self.assertEqual(published["services"]["core"]["function_version"], "1")
            self.assertEqual(published["services"]["auth"]["artifacts"]["api"]["sha256"], api_sha)

    def test_rejects_invalid_adopted_baseline(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "baseline.json"
            path.write_text(json.dumps({"record_type": "candidate_release"}))

            with self.assertRaisesRegex(ValueError, "identity or schema"):
                publisher.read_adopted_baseline(path)


if __name__ == "__main__":
    unittest.main()
