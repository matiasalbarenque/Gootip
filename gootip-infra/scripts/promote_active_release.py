"""Promote a verified candidate after activation and smoke checks using S3 CAS."""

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

from verify_migration_results import verify_results

ACCOUNT_ID = "254234664925"
REGION = "us-east-2"
BUCKET = f"gootip-deployment-artifacts-{ACCOUNT_ID}"
ACTIVE_KEY = "releases/dev/active.json"
SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
VERSION_RE = re.compile(r"^[1-9][0-9]*$")


class PromotionError(ValueError):
    pass


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def verify_deployment_identity() -> None:
    result = subprocess.run(
        ["aws", "sts", "get-caller-identity", "--output", "json"],
        check=False,
        capture_output=True,
        text=True,
    )
    if result.returncode:
        raise PromotionError("cannot verify the deployment role identity")
    identity = json.loads(result.stdout)
    expected = f"arn:aws:sts::{ACCOUNT_ID}:assumed-role/gootip-ci-deployment/"
    if identity.get("Account") != ACCOUNT_ID or not str(
        identity.get("Arn", "")
    ).startswith(expected):
        raise PromotionError("active-pointer promotion requires the CI deployment role")


def aws_json(arguments: list[str]) -> dict:
    result = subprocess.run(
        ["aws", *arguments, "--region", REGION, "--output", "json"],
        check=False,
        capture_output=True,
        text=True,
    )
    if result.returncode:
        match = re.search(r"An error occurred \(([A-Za-z0-9_.-]+)\)", result.stderr)
        code = match.group(1) if match else f"exit-{result.returncode}"
        raise PromotionError(
            f"AWS {arguments[0]} {arguments[1]} failed: {code}; not retried"
        )
    return json.loads(result.stdout)


def verified_alias_version(service: str, api_sha256: str) -> str:
    function_name = f"gootip-{service}-dev"
    alias = aws_json(
        ["lambda", "get-alias", "--function-name", function_name, "--name", "stable"]
    )
    version = str(alias.get("FunctionVersion", ""))
    routing = alias.get("RoutingConfig", {}).get("AdditionalVersionWeights", {})
    if not VERSION_RE.fullmatch(version) or routing:
        raise PromotionError(f"{service} stable alias is weighted or not numeric")
    configuration = aws_json(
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
        actual_sha256 = base64.b64decode(
            configuration["CodeSha256"], validate=True
        ).hex()
    except (KeyError, ValueError, TypeError) as error:
        raise PromotionError(
            f"{service} stable version has no valid code digest"
        ) from error
    if actual_sha256 != api_sha256:
        raise PromotionError(
            f"{service} stable alias does not serve the candidate API artifact"
        )
    return version


def build_active_record(
    candidate: dict,
    *,
    candidate_key: str,
    candidate_version: str,
    candidate_sha256: str,
    activation_plan_sha256: str,
    migration_results: dict,
    smoke_report: dict,
    auth_runner_version: str,
    core_runner_version: str,
    workflow_run_id: str,
    workflow_run_url: str,
    baseline_sha256: str,
    alias_versions: dict[str, str],
    authenticated_smoke_report: dict | None = None,
) -> dict:
    if (
        candidate.get("record_type") != "candidate_release"
        or candidate.get("schema_version") != 1
        or candidate.get("aws_account_id") != ACCOUNT_ID
        or candidate.get("region") != REGION
        or not re.fullmatch(r"[0-9a-f]{40}", str(candidate.get("commit_sha", "")))
        or not re.fullmatch(
            r"https://[A-Za-z0-9.-]+", str(candidate.get("api_origin", ""))
        )
        or not re.fullmatch(r"[0-9]+", str(candidate.get("workflow_run_id", "")))
        or not SHA256_RE.fullmatch(candidate_sha256)
        or not SHA256_RE.fullmatch(activation_plan_sha256)
        or not SHA256_RE.fullmatch(baseline_sha256)
        or candidate_key
        != (
            f"releases/dev/candidates/{candidate.get('commit_sha')}/"
            f"{candidate.get('workflow_run_id')}/{candidate_sha256}.json"
        )
        or not isinstance(candidate_version, str)
        or candidate_version in {"", "null"}
        or not re.fullmatch(r"[0-9]+", workflow_run_id)
        or not workflow_run_url.startswith("https://github.com/")
    ):
        raise PromotionError("promotion release identity is incomplete or inconsistent")
    smoke_results = smoke_report.get("results")
    if (
        smoke_report.get("all_passed") is not True
        or smoke_report.get("requests_sent") != 5
        or smoke_report.get("origin") != candidate.get("api_origin")
        or smoke_report.get("authorization_header_on_protected_probe") is not False
        or not isinstance(smoke_results, list)
        or [item.get("status") for item in smoke_results] != [200, 200, 200, 200, 401]
    ):
        raise PromotionError("active release requires all five bounded smoke checks")

    services = candidate.get("services")
    if not isinstance(services, dict) or set(services) != {"auth", "core"}:
        raise PromotionError("candidate does not contain exactly Auth and Core")
    if any(
        item.get("evidence_type") == "validate_only"
        for item in migration_results.values()
    ):
        try:
            verify_results(
                candidate,
                migration_results,
                {"auth": auth_runner_version, "core": core_runner_version},
            )
        except (ValueError, KeyError) as error:
            raise PromotionError(
                "read-only migration evidence is not verified"
            ) from error
    if authenticated_smoke_report is not None and (
        authenticated_smoke_report.get("origin") != candidate["api_origin"]
        or any(
            authenticated_smoke_report.get(field) is not True
            for field in (
                "all_passed",
                "auth_database_verified",
                "authorized_core_write_verified",
                "disposable_product_archived",
                "unauthorized_write_denied",
                "session_revoked",
            )
        )
    ):
        raise PromotionError("authenticated smoke evidence is incomplete")
    active_services = {}
    for service, runner_version in (
        ("auth", auth_runner_version),
        ("core", core_runner_version),
    ):
        detail = services[service]
        migration_artifact = detail["artifacts"]["migration"]
        migration = migration_results.get(service, {})
        if (
            migration.get("status")
            != (
                "succeeded"
                if migration.get("evidence_type") == "validate_only"
                else "verified"
            )
            or migration.get("runner_version") != runner_version
            or migration.get("manifest_sha256")
            != migration_artifact.get("migration_manifest_sha256")
            or not SHA256_RE.fullmatch(str(migration.get("history_sha256", "")))
            or migration.get("pending") != []
        ):
            raise PromotionError(f"{service} migration evidence is not verified")
        version = alias_versions.get(service)
        if not isinstance(version, str) or not VERSION_RE.fullmatch(version):
            raise PromotionError(f"{service} alias version is invalid")
        artifacts = detail.get("artifacts", {})
        for artifact_name in ("api", "migration"):
            artifact = artifacts.get(artifact_name, {})
            if (
                not SHA256_RE.fullmatch(str(artifact.get("sha256", "")))
                or not artifact.get("s3_key")
                or not artifact.get("s3_version_id")
                or artifact.get("s3_version_id") == "null"
            ):
                raise PromotionError(
                    f"{service} {artifact_name} artifact is not version-pinned"
                )
        active_services[service] = {
            **detail,
            "function_version": version,
            "migration_runner_version": runner_version,
            "migration_history_sha256": migration["history_sha256"],
        }
    layer = candidate.get("layer", {})
    if (
        not SHA256_RE.fullmatch(str(layer.get("sha256", "")))
        or not layer.get("s3_key")
        or not layer.get("s3_version_id")
        or layer.get("s3_version_id") == "null"
    ):
        raise PromotionError("candidate layer is not version-pinned")

    return {
        **candidate,
        "record_type": "active_release",
        "workflow_run_id": workflow_run_id,
        "workflow_run_url": workflow_run_url,
        "services": active_services,
        "candidate_record": {
            "key": candidate_key,
            "version_id": candidate_version,
            "sha256": candidate_sha256,
        },
        "activation_evidence": {
            "workflow_run_id": workflow_run_id,
            "workflow_run_url": workflow_run_url,
            "activation_plan_sha256": activation_plan_sha256,
            "adopted_baseline_sha256": baseline_sha256,
            "smoke_checked_at_utc": smoke_report["checked_at_utc"],
            "smoke_report_sha256": hashlib.sha256(
                json.dumps(smoke_report, sort_keys=True, separators=(",", ":")).encode()
            ).hexdigest(),
            **(
                {
                    "authenticated_smoke_report_sha256": hashlib.sha256(
                        json.dumps(
                            authenticated_smoke_report,
                            sort_keys=True,
                            separators=(",", ":"),
                        ).encode()
                    ).hexdigest()
                }
                if authenticated_smoke_report is not None
                else {}
            ),
        },
    }


def put_active_pointer(record: dict, expected_etag: str | None) -> dict:
    payload = json.dumps(record, indent=2, sort_keys=True).encode() + b"\n"
    with tempfile.NamedTemporaryFile(prefix="gootip-active-", suffix=".json") as temp:
        temp.write(payload)
        temp.flush()
        command = [
            "s3api",
            "put-object",
            "--bucket",
            BUCKET,
            "--key",
            ACTIVE_KEY,
            "--body",
            temp.name,
            "--expected-bucket-owner",
            ACCOUNT_ID,
            "--server-side-encryption",
            "AES256",
            "--content-type",
            "application/json",
        ]
        if expected_etag:
            command.extend(["--if-match", expected_etag])
        else:
            command.extend(["--if-none-match", "*"])
        response = aws_json(command)
    version_id = response.get("VersionId")
    if not version_id or version_id == "null":
        raise PromotionError(
            "active-pointer write did not return an immutable VersionId"
        )
    digest = hashlib.sha256(payload).hexdigest()
    with tempfile.NamedTemporaryFile(prefix="gootip-active-check-") as received:
        metadata = aws_json(
            [
                "s3api",
                "get-object",
                "--bucket",
                BUCKET,
                "--key",
                ACTIVE_KEY,
                "--expected-bucket-owner",
                ACCOUNT_ID,
                received.name,
            ]
        )
        if (
            metadata.get("VersionId") != version_id
            or metadata.get("ServerSideEncryption") != "AES256"
            or sha256_file(Path(received.name)) != digest
        ):
            raise PromotionError(
                "active-pointer read-back did not match the written version"
            )
    return {"version_id": version_id, "sha256": digest}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--candidate", type=Path, required=True)
    parser.add_argument("--candidate-key", required=True)
    parser.add_argument("--candidate-version", required=True)
    parser.add_argument("--candidate-sha256", required=True)
    parser.add_argument("--activation-plan-sha256", required=True)
    parser.add_argument("--migration-results", type=Path, required=True)
    parser.add_argument("--smoke-report", type=Path, required=True)
    parser.add_argument("--authenticated-smoke-report", type=Path)
    parser.add_argument("--auth-runner-version", required=True)
    parser.add_argument("--core-runner-version", required=True)
    parser.add_argument("--baseline", type=Path, required=True)
    parser.add_argument("--workflow-run-id", required=True)
    parser.add_argument("--workflow-run-url", required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    try:
        verify_deployment_identity()
        candidate = json.loads(args.candidate.read_text())
        if sha256_file(args.candidate) != args.candidate_sha256:
            raise PromotionError("candidate record SHA-256 mismatch")
        baseline = json.loads(args.baseline.read_text())
        baseline_sha256 = sha256_file(args.baseline)
        if (
            baseline.get("record_type") != "adopted_baseline"
            or baseline.get("aws_account_id") != ACCOUNT_ID
            or baseline.get("region") != REGION
            or candidate.get("adopted_baseline_sha256") != baseline_sha256
        ):
            raise PromotionError(
                "candidate is not bound to the committed adoption baseline"
            )
        migration_results = json.loads(args.migration_results.read_text())
        smoke_report = json.loads(args.smoke_report.read_text())
        versions = {
            service: verified_alias_version(
                service,
                candidate["services"][service]["artifacts"]["api"]["sha256"],
            )
            for service in ("auth", "core")
        }
        record = build_active_record(
            candidate,
            candidate_key=args.candidate_key,
            candidate_version=args.candidate_version,
            candidate_sha256=args.candidate_sha256,
            activation_plan_sha256=args.activation_plan_sha256,
            migration_results=migration_results,
            smoke_report=smoke_report,
            auth_runner_version=args.auth_runner_version,
            core_runner_version=args.core_runner_version,
            workflow_run_id=args.workflow_run_id,
            workflow_run_url=args.workflow_run_url,
            baseline_sha256=baseline_sha256,
            alias_versions=versions,
            authenticated_smoke_report=json.loads(
                args.authenticated_smoke_report.read_text()
            )
            if args.authenticated_smoke_report
            else None,
        )
        expected_etag = candidate.get("previous_active_record_etag")
        result = put_active_pointer(record, expected_etag)
        args.output.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n")
    except (
        OSError,
        KeyError,
        TypeError,
        json.JSONDecodeError,
        PromotionError,
        subprocess.SubprocessError,
    ) as error:
        print(
            f"active release promotion failed; reconcile the pointer before any retry: {error}",
            file=sys.stderr,
        )
        return 1
    print("Verified release promoted with a conditional active-pointer write.")
    print(json.dumps(result, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
