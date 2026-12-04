"""Resolve exact published application and migration-runner versions after prepare."""

from __future__ import annotations

import argparse
import base64
import json
import re
import subprocess
import sys
from pathlib import Path

ACCOUNT_ID = "254234664925"
REGION = "us-east-2"
VERSION_RE = re.compile(r"^[1-9][0-9]*$")


class VersionResolutionError(ValueError):
    pass


def aws_json(args: list[str]) -> dict:
    result = subprocess.run(
        ["aws", *args, "--region", REGION, "--output", "json"],
        capture_output=True,
        text=True,
    )
    if result.returncode:
        raise VersionResolutionError(
            f"AWS read failed for {' '.join(args)} (exit {result.returncode}): "
            f"{result.stderr.strip() or 'no AWS diagnostic'}"
        )
    try:
        return json.loads(result.stdout)
    except json.JSONDecodeError as error:
        raise VersionResolutionError(
            f"AWS returned invalid JSON for {' '.join(args)}"
        ) from error


def digest_base64(artifact_sha256: str) -> str:
    try:
        return base64.b64encode(bytes.fromhex(artifact_sha256)).decode()
    except ValueError as error:
        raise VersionResolutionError("candidate artifact digest is invalid") from error


def numeric_versions(function_name: str, expected_code_sha256: str) -> list[str]:
    response = aws_json(
        ["lambda", "list-versions-by-function", "--function-name", function_name]
    )
    return sorted(
        {
            str(item["Version"])
            for item in response.get("Versions", [])
            if VERSION_RE.fullmatch(str(item.get("Version", "")))
            and item.get("CodeSha256") == expected_code_sha256
        },
        key=int,
    )


def assert_version_code(function_name: str, version: str, expected_sha: str) -> None:
    if not VERSION_RE.fullmatch(version):
        raise VersionResolutionError("selected function version is not numeric")
    config = aws_json(
        [
            "lambda",
            "get-function-configuration",
            "--function-name",
            function_name,
            "--qualifier",
            version,
        ]
    )
    if config.get("CodeSha256") != expected_sha or config.get("Version") != version:
        raise VersionResolutionError(
            f"published code version/hash mismatch: {function_name}:{version}"
        )


def resolve_api_versions(candidate: dict) -> dict:
    resolved: dict[str, dict[str, str]] = {}
    for service in ("auth", "core"):
        details = candidate["services"][service]
        api_name = f"gootip-{service}-dev"
        api_sha = digest_base64(details["artifacts"]["api"]["sha256"])
        recorded_version = details.get("function_version")
        if recorded_version:
            api_version = str(recorded_version)
            assert_version_code(api_name, api_version, api_sha)
        else:
            matches = numeric_versions(api_name, api_sha)
            if not matches:
                raise VersionResolutionError(f"no published API version matches {service} artifact")
            api_version = matches[-1]
            assert_version_code(api_name, api_version, api_sha)

        resolved[service] = {"api_version": api_version}
    return resolved


def resolve_versions(candidate: dict) -> dict:
    resolved = resolve_api_versions(candidate)
    for service in ("auth", "core"):
        details = candidate["services"][service]
        runner_name = f"gootip-dev-{service}-migrations"
        migration_sha = digest_base64(details["artifacts"]["migration"]["sha256"])
        runner_matches = numeric_versions(runner_name, migration_sha)
        if not runner_matches:
            raise VersionResolutionError(f"no published migration runner matches {service} artifact")
        alias = aws_json(
            ["lambda", "get-alias", "--function-name", runner_name, "--name", "deployment"]
        )
        runner_version = str(alias.get("FunctionVersion", ""))
        if (
            not VERSION_RE.fullmatch(runner_version)
            or alias.get("RoutingConfig", {}).get("AdditionalVersionWeights", {})
            or runner_version not in runner_matches
        ):
            raise VersionResolutionError(f"{service} deployment alias does not target the candidate runner")
        assert_version_code(runner_name, runner_version, migration_sha)
        resolved[service]["runner_version"] = runner_version
    return resolved


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--candidate", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--api-only", action="store_true")
    args = parser.parse_args()
    try:
        candidate = json.loads(args.candidate.read_text())
        result = (
            resolve_api_versions(candidate)
            if args.api_only
            else resolve_versions(candidate)
        )
        args.output.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n")
    except (
        OSError,
        KeyError,
        TypeError,
        json.JSONDecodeError,
        VersionResolutionError,
    ) as error:
        print(f"prepared version check failed closed: {error}", file=sys.stderr)
        return 1
    print(
        "Exact candidate API versions verified."
        if args.api_only
        else "Exact prepared API and migration-runner versions verified."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
