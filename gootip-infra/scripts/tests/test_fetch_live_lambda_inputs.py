from __future__ import annotations

import sys
import unittest
from pathlib import Path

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
