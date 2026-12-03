"""Reconcile active pointer/baseline identity with the live stable aliases."""

from __future__ import annotations

import argparse
import base64
import hashlib
import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path

import publish_release_artifacts as publisher
import verify_release_artifacts as verifier

ACCOUNT_ID = "254234664925"
REGION = "us-east-2"
BUCKET = f"gootip-deployment-artifacts-{ACCOUNT_ID}"
ACTIVE_KEY = "releases/dev/active.json"
API_ID = "nzdgsp46z3"
VERSION_RE = re.compile(r"^[1-9][0-9]*$")


class ReleaseStateError(ValueError):
    pass


def identity() -> dict:
    return aws_json(["sts", "get-caller-identity"])


def aws_json(args: list[str]) -> dict:
    result = subprocess.run(
        ["aws", *args, "--region", REGION, "--output", "json"],
        capture_output=True,
        text=True,
    )
    if result.returncode:
        raise ReleaseStateError("AWS release-state read failed")
    return json.loads(result.stdout)


def verify_role() -> None:
    caller = identity()
    if (
        caller.get("Account") != ACCOUNT_ID
        or not str(caller.get("Arn", "")).startswith(
            f"arn:aws:sts::{ACCOUNT_ID}:assumed-role/gootip-ci-deployment/"
        )
    ):
        raise ReleaseStateError("release state verification requires the deployment role")


def read_active_pointer() -> tuple[dict | None, str | None, str | None, str | None]:
    with tempfile.TemporaryDirectory(prefix="gootip-active-state-") as temp:
        path = Path(temp) / "active.json"
        result = subprocess.run(
            [
                "aws",
                "s3api",
                "get-object",
                "--bucket",
                BUCKET,
                "--key",
                ACTIVE_KEY,
                "--region",
                REGION,
                str(path),
            ],
            capture_output=True,
            text=True,
        )
        if result.returncode:
            if "NoSuchKey" in result.stderr or "404" in result.stderr:
                return None, None, None, None
            raise ReleaseStateError("active pointer could not be read")
        metadata = json.loads(result.stdout)
        version_id = metadata.get("VersionId")
        etag = metadata.get("ETag")
        if not version_id or version_id == "null" or not etag:
            raise ReleaseStateError("active pointer is not versioned or lacks an ETag")
        active = verifier.load_active_release(path)
        if active["aws_account_id"] != ACCOUNT_ID:
            raise ReleaseStateError("active pointer belongs to another account")
        return active, version_id, etag, hashlib.sha256(path.read_bytes()).hexdigest()


def alias_snapshot(service: str) -> dict:
    function_name = f"gootip-{service}-dev"
    alias = aws_json(
        ["lambda", "get-alias", "--function-name", function_name, "--name", "stable"]
    )
    version = str(alias.get("FunctionVersion", ""))
    if (
        not VERSION_RE.fullmatch(version)
        or alias.get("RoutingConfig", {}).get("AdditionalVersionWeights", {})
    ):
        raise ReleaseStateError(f"{service} stable alias is weighted or invalid")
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
    try:
        code_sha256 = base64.b64decode(config["CodeSha256"], validate=True).hex()
    except (KeyError, ValueError, TypeError) as error:
        raise ReleaseStateError(f"{service} stable version code digest is invalid") from error
    return {"version": version, "code_sha256": code_sha256}


def verify_candidate_precondition(
    candidate: dict,
    baseline: dict,
    baseline_sha256: str,
    active: dict | None,
    active_version_id: str | None,
    active_etag: str | None,
    active_sha256: str | None,
) -> dict:
    if candidate.get("record_type") != "candidate_release":
        raise ReleaseStateError("input is not a candidate release")
    if candidate.get("adopted_baseline_sha256") != baseline_sha256:
        raise ReleaseStateError("candidate references a different adopted baseline")
    if active is None:
        if (
            candidate.get("previous_active_record_version_id") is not None
            or candidate.get("previous_active_record_etag") is not None
        ):
            raise ReleaseStateError("candidate was published against a different active pointer")
        expected = {
            service: {
                "version": details["stable_version"],
                "code_sha256": details["api_artifact_sha256"],
            }
            for service, details in baseline["services"].items()
        }
    else:
        if (
            candidate.get("previous_active_record_version_id") != active_version_id
            or candidate.get("previous_active_record_etag") != active_etag
            or candidate.get("previous_active_record_sha256") != active_sha256
        ):
            raise ReleaseStateError("candidate was published against a stale active pointer")
        expected = {
            service: {
                "version": details["function_version"],
                "code_sha256": details["artifacts"]["api"]["sha256"],
            }
            for service, details in active["services"].items()
        }

    snapshots = {service: alias_snapshot(service) for service in ("auth", "core")}
    if snapshots != expected:
        raise ReleaseStateError(
            "stable aliases differ from the active release or adopted baseline; "
            "reconcile manually before a new deployment"
        )
    return {
        "active_record_version_id": active_version_id,
        "active_record_etag": active_etag,
        "baseline_sha256": baseline_sha256,
        "stable_aliases": snapshots,
    }


def verify_expected_aliases(expected: dict[str, str], candidate: dict) -> dict:
    observed = {}
    for service in ("auth", "core"):
        version = expected.get(service)
        if not isinstance(version, str) or not VERSION_RE.fullmatch(version):
            raise ReleaseStateError(f"expected {service} alias version is invalid")
        snapshot = alias_snapshot(service)
        expected_sha = candidate["services"][service]["artifacts"]["api"]["sha256"]
        if snapshot != {"version": version, "code_sha256": expected_sha}:
            raise ReleaseStateError(f"{service} stable alias does not match activation target")
        observed[service] = snapshot
    api = aws_json(["apigatewayv2", "get-api", "--api-id", API_ID])
    if api.get("Name") != "gootip-auth-dev":
        raise ReleaseStateError("configured API ID is not the active Gootip HTTP API")
    integrations = aws_json(
        ["apigatewayv2", "get-integrations", "--api-id", API_ID]
    ).get("Items", [])
    if len(integrations) != 2:
        raise ReleaseStateError("active HTTP API does not have exactly two integrations")
    for service in ("auth", "core"):
        expected_arn = (
            f"arn:aws:lambda:{REGION}:{ACCOUNT_ID}:function:gootip-{service}-dev:"
            f"{expected[service]}"
        )
        matching = [
            integration
            for integration in integrations
            if expected_arn in str(integration.get("IntegrationUri", ""))
        ]
        if (
            len(matching) != 1
            or matching[0].get("IntegrationType") != "AWS_PROXY"
            or matching[0].get("PayloadFormatVersion") != "2.0"
        ):
            raise ReleaseStateError(
                f"{service} HTTP API integration does not target its exact stable version"
            )
    return {"stable_aliases": observed, "api_id": API_ID, "integrations": 2}


def main() -> int:
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="command", required=True)
    preflight = sub.add_parser("preflight")
    preflight.add_argument("--candidate", type=Path, required=True)
    preflight.add_argument("--baseline", type=Path, required=True)
    preflight.add_argument("--output", type=Path, required=True)
    aliases = sub.add_parser("aliases")
    aliases.add_argument("--candidate", type=Path, required=True)
    aliases.add_argument("--expected-auth-version", required=True)
    aliases.add_argument("--expected-core-version", required=True)
    args = parser.parse_args()
    try:
        verify_role()
        candidate = json.loads(args.candidate.read_text())
        if args.command == "preflight":
            baseline, baseline_sha = publisher.read_adopted_baseline(args.baseline)
            active, active_version, active_etag, active_sha = read_active_pointer()
            result = verify_candidate_precondition(
                candidate,
                baseline,
                baseline_sha,
                active,
                active_version,
                active_etag,
                active_sha,
            )
            args.output.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n")
        else:
            result = verify_expected_aliases(
                {
                    "auth": args.expected_auth_version,
                    "core": args.expected_core_version,
                },
                candidate,
            )
            print(json.dumps(result, sort_keys=True))
    except (
        OSError,
        KeyError,
        TypeError,
        json.JSONDecodeError,
        ReleaseStateError,
    ) as error:
        print(f"release state verification failed closed: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
