from __future__ import annotations

import base64
import hashlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

SCRIPTS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SCRIPTS))

import fetch_live_lambda_inputs as fetcher  # noqa: E402


class FetchLiveLambdaInputsTests(unittest.TestCase):
    def test_accepts_only_expected_latest_lambda_and_signed_aws_location(self):
        location, digest = fetcher.validate_payload(
            "auth",
            {
                "Configuration": {
                    "FunctionArn": "arn:aws:lambda:us-east-2:254234664925:function:gootip-auth-dev",
                    "Version": "$LATEST",
                    "CodeSha256": "sha256-base64",
                },
                "Code": {
                    "Location": "https://awslambda-us-east-2-tasks.s3.us-east-2.amazonaws.com/archive"
                },
            },
        )

        self.assertEqual(
            location,
            "https://awslambda-us-east-2-tasks.s3.us-east-2.amazonaws.com/archive",
        )
        self.assertEqual(digest, "sha256-base64")

    def test_db_config_uses_its_exact_function_identity_and_canonical_path(self):
        location, digest = fetcher.validate_payload(
            "db-config",
            {
                "Configuration": {
                    "FunctionArn": "arn:aws:lambda:us-east-2:254234664925:function:lambda_db_config",
                    "Version": "$LATEST",
                    "CodeSha256": "deployed-hash",
                },
                "Code": {
                    "Location": "https://awslambda-us-east-2-tasks.s3.us-east-2.amazonaws.com/archive"
                },
            },
        )

        self.assertTrue(location.startswith("https://"))
        self.assertEqual(digest, "deployed-hash")
        with self.assertRaisesRegex(fetcher.FetchError, "canonical service ZIP path"):
            fetcher.download("db-config", Path("gootip-db-config/not-lambda.zip"))

    @patch("fetch_live_lambda_inputs.urllib.request.urlopen")
    @patch("fetch_live_lambda_inputs.subprocess.run")
    def test_download_verifies_db_config_code_hash(self, run, urlopen):
        package = b"deployed lambda zip"
        run.return_value.stdout = json.dumps(
            {
                "Configuration": {
                    "FunctionArn": "arn:aws:lambda:us-east-2:254234664925:function:lambda_db_config",
                    "Version": "$LATEST",
                    "CodeSha256": base64.b64encode(
                        hashlib.sha256(package).digest()
                    ).decode(),
                },
                "Code": {
                    "Location": "https://awslambda-us-east-2-tasks.s3.us-east-2.amazonaws.com/archive"
                },
            }
        )
        urlopen.return_value = io.BytesIO(package)

        with tempfile.TemporaryDirectory() as directory:
            destination = Path(directory) / "gootip-db-config/lambda.zip"
            digest = fetcher.download("db-config", destination)

            self.assertEqual(digest, hashlib.sha256(package).hexdigest())
            self.assertEqual(destination.read_bytes(), package)

        self.assertIn("lambda_db_config", run.call_args.args[0])

    def test_rejects_wrong_function_version_and_non_aws_download_url(self):
        payload = {
            "Configuration": {
                "FunctionArn": "arn:aws:lambda:us-east-2:254234664925:function:gootip-auth-dev",
                "Version": "3",
                "CodeSha256": "sha256-base64",
            },
            "Code": {"Location": "https://attacker.example/archive"},
        }
        with self.assertRaisesRegex(fetcher.FetchError, "exact dev function"):
            fetcher.validate_payload("auth", payload)

        payload["Configuration"]["Version"] = "$LATEST"
        with self.assertRaisesRegex(fetcher.FetchError, "invalid package location"):
            fetcher.validate_payload("auth", payload)

    def test_rejects_a_noncanonical_output_path(self):
        with self.assertRaisesRegex(fetcher.FetchError, "canonical service ZIP path"):
            fetcher.download("auth", Path("somewhere/not-auth.zip"))


if __name__ == "__main__":
    unittest.main()
