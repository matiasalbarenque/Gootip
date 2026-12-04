from __future__ import annotations

import base64
import sys
import unittest
from unittest.mock import patch

SCRIPTS = __import__("pathlib").Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SCRIPTS))

import prepared_release_versions as prepared


def code_sha(value: str) -> str:
    return base64.b64encode(bytes.fromhex(value)).decode()


class PreparedReleaseVersionsTests(unittest.TestCase):
    def setUp(self):
        self.candidate = {
            "services": {
                service: {
                    "function_version": "2",
                    "artifacts": {
                        "api": {"sha256": "a" * 64},
                        "migration": {"sha256": "b" * 64},
                    },
                }
                for service in ("auth", "core")
            }
        }

    @patch("prepared_release_versions.aws_json")
    def test_resolves_only_alias_version_matching_candidate_migration_hash(self, aws_json):
        def response(args):
            if args[:2] == ["lambda", "list-versions-by-function"]:
                function = args[3]
                return {
                    "Versions": [
                        {"Version": "2", "CodeSha256": code_sha("a" * 64)}
                        if function in ("gootip-auth-dev", "gootip-core-dev")
                        else {"Version": "7", "CodeSha256": code_sha("b" * 64)}
                    ]
                }
            if args[:2] == ["lambda", "get-function-configuration"]:
                function = args[3]
                return {"Version": args[-1], "CodeSha256": code_sha(
                    "a" * 64 if function in ("gootip-auth-dev", "gootip-core-dev") else "b" * 64
                )}
            return {"FunctionVersion": "7", "RoutingConfig": {}}

        aws_json.side_effect = response
        versions = prepared.resolve_versions(self.candidate)
        self.assertEqual(versions["auth"]["runner_version"], "7")
        self.assertEqual(versions["core"]["runner_version"], "7")

    @patch("prepared_release_versions.aws_json")
    def test_rejects_alias_without_candidate_runner_hash(self, aws_json):
        def response(args):
            if args[:2] == ["lambda", "list-versions-by-function"]:
                function = args[3]
                digest = "a" * 64 if function in ("gootip-auth-dev", "gootip-core-dev") else "b" * 64
                return {"Versions": [{"Version": "2" if digest[0] == "a" else "7", "CodeSha256": code_sha(digest)}]}
            if args[:2] == ["lambda", "get-function-configuration"]:
                function = args[3]
                digest = "a" * 64 if function in ("gootip-auth-dev", "gootip-core-dev") else "b" * 64
                return {"Version": args[-1], "CodeSha256": code_sha(digest)}
            return {"FunctionVersion": "8", "RoutingConfig": {}}

        aws_json.side_effect = response
        with self.assertRaisesRegex(prepared.VersionResolutionError, "does not target"):
            prepared.resolve_versions(self.candidate)

    @patch("prepared_release_versions.aws_json")
    def test_api_only_does_not_read_or_resolve_migration_runners(self, aws_json):
        def response(args):
            if args[:2] == ["lambda", "list-versions-by-function"]:
                return {"Versions": [{"Version": "2", "CodeSha256": code_sha("a" * 64)}]}
            return {"Version": args[-1], "CodeSha256": code_sha("a" * 64)}

        aws_json.side_effect = response
        versions = prepared.resolve_api_versions(self.candidate)
        self.assertEqual(versions["auth"], {"api_version": "2"})
        self.assertEqual(versions["core"], {"api_version": "2"})
        self.assertEqual(aws_json.call_count, 2)
        self.assertFalse(
            any("migrations" in call.args[0][3] for call in aws_json.call_args_list)
        )


if __name__ == "__main__":
    unittest.main()
