"""Execute and validate the existing Auth/Core migration runner contracts."""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path

ACCOUNT_ID = "254234664925"
REGION = "us-east-2"
DIGEST_RE = re.compile(r"^[0-9a-f]{64}$")
COMMIT_RE = re.compile(r"^[0-9a-f]{40}$")
VERSION_RE = re.compile(r"^[1-9][0-9]*$")


class MigrationError(ValueError):
    pass


def validate_invoke(
    service: str,
    operation: str,
    expected_run_id: str,
    expected_commit: str,
    expected_manifest_sha256: str,
    expected_version: str,
    invoke_metadata: dict,
    response: dict,
    *,
    expected_history_sha256: str | None = None,
) -> dict:
    if service not in {"auth", "core"} or operation not in {"validate", "apply"}:
        raise MigrationError("unsupported migration service or operation")
    if not VERSION_RE.fullmatch(expected_version):
        raise MigrationError("migration runner version is invalid")
    if (
        invoke_metadata.get("StatusCode") != 200
        or invoke_metadata.get("FunctionError")
        or invoke_metadata.get("ExecutedVersion") != expected_version
    ):
        raise MigrationError(
            "migration invocation status or executed version mismatch: "
            f"status={invoke_metadata.get('StatusCode')}, "
            f"executed_version={invoke_metadata.get('ExecutedVersion')}, "
            f"function_error={invoke_metadata.get('FunctionError') or 'none'}"
        )
    pending_field = "pending_ids" if service == "auth" else "pending_names"
    applied_field = "applied_ids" if service == "auth" else "applied_names"
    if (
        response.get("operation") != operation
        or response.get("run_id") != expected_run_id
        or response.get("commit_sha") != expected_commit
        or response.get("status") not in (
            {"succeeded"} if operation == "validate" else {"succeeded", "no_changes"}
        )
        or response.get("error_code") is not None
        or response.get("manifest_sha256") != expected_manifest_sha256
        or not DIGEST_RE.fullmatch(str(response.get("history_sha256", "")))
        or not isinstance(response.get(pending_field), list)
        or not isinstance(response.get(applied_field), list)
    ):
        raise MigrationError(
            "migration response identity or status is invalid: "
            f"status={response.get('status')}, "
            f"error_code={response.get('error_code') or 'none'}, "
            f"operation={response.get('operation')}, "
            f"run_id={response.get('run_id')}"
        )
    if expected_history_sha256 is not None and response["history_sha256"] != expected_history_sha256:
        raise MigrationError("migration history changed unexpectedly")
    if operation == "apply" and response[pending_field]:
        raise MigrationError("migration apply returned pending migrations")
    return response


def invoke(
    service: str,
    operation: str,
    *,
    commit_sha: str,
    manifest_sha256: str,
    runner_version: str,
    run_id_prefix: str,
    expected_history_sha256: str | None = None,
) -> dict:
    if not COMMIT_RE.fullmatch(commit_sha) or not DIGEST_RE.fullmatch(manifest_sha256):
        raise MigrationError("migration artifact identity is malformed")
    if not re.fullmatch(r"[A-Za-z0-9._-]{1,90}", run_id_prefix):
        raise MigrationError("migration correlation prefix is invalid")
    run_id = f"{run_id_prefix}-{service}-{operation}"
    request = {
        "operation": operation,
        "run_id": run_id,
        "commit_sha": commit_sha,
        "expected_manifest_sha256": manifest_sha256,
    }
    if service == "core" and operation == "apply":
        if not expected_history_sha256:
            raise MigrationError("Core apply requires the pre-apply history digest")
        request["expected_history_sha256"] = expected_history_sha256
    elif service == "auth" and operation == "validate" and expected_history_sha256:
        request["expected_history_sha256"] = expected_history_sha256

    function_name = (
        f"gootip-dev-{service}-migrations" if service == "auth"
        else "gootip-dev-core-migrations"
    )
    function_arn = (
        f"arn:aws:lambda:{REGION}:{ACCOUNT_ID}:function:{function_name}:deployment"
    )
    with tempfile.TemporaryDirectory(prefix="gootip-migration-") as temp:
        root = Path(temp)
        request_path = root / "request.json"
        response_path = root / "response.json"
        metadata_path = root / "invoke.json"
        request_path.write_text(json.dumps(request, separators=(",", ":")))
        result = subprocess.run(
            [
                "aws",
                "lambda",
                "invoke",
                "--region",
                REGION,
                "--function-name",
                function_arn,
                "--invocation-type",
                "RequestResponse",
                "--cli-binary-format",
                "raw-in-base64-out",
                "--payload",
                f"file://{request_path}",
                str(response_path),
                "--output",
                "json",
                "--cli-connect-timeout",
                "10",
                "--cli-read-timeout",
                "330",
            ],
            capture_output=True,
            text=True,
        )
        if result.returncode:
            raise MigrationError(
                f"migration Lambda AWS CLI invocation failed (exit {result.returncode})"
            )
        try:
            metadata = json.loads(result.stdout)
            response = json.loads(response_path.read_text())
        except (OSError, json.JSONDecodeError) as error:
            raise MigrationError("migration Lambda returned an invalid payload") from error
    return validate_invoke(
        service,
        operation,
        run_id,
        commit_sha,
        manifest_sha256,
        runner_version,
        metadata,
        response,
        expected_history_sha256=expected_history_sha256
        if operation == "validate"
        else None,
    )


def run_service(
    service: str,
    *,
    commit_sha: str,
    manifest_sha256: str,
    runner_version: str,
    run_id_prefix: str,
) -> dict:
    validated = invoke(
        service,
        "validate",
        commit_sha=commit_sha,
        manifest_sha256=manifest_sha256,
        runner_version=runner_version,
        run_id_prefix=run_id_prefix,
    )
    applied = invoke(
        service,
        "apply",
        commit_sha=commit_sha,
        manifest_sha256=manifest_sha256,
        runner_version=runner_version,
        run_id_prefix=run_id_prefix,
        expected_history_sha256=validated["history_sha256"],
    )
    post_validate = invoke(
        service,
        "validate",
        commit_sha=commit_sha,
        manifest_sha256=manifest_sha256,
        runner_version=runner_version,
        run_id_prefix=f"{run_id_prefix}-post",
        expected_history_sha256=applied["history_sha256"],
    )
    if post_validate["pending_ids" if service == "auth" else "pending_names"]:
        raise MigrationError("post-apply validation reports pending migrations")
    repeated = invoke(
        service,
        "apply",
        commit_sha=commit_sha,
        manifest_sha256=manifest_sha256,
        runner_version=runner_version,
        run_id_prefix=f"{run_id_prefix}-repeat",
        expected_history_sha256=post_validate["history_sha256"],
    )
    if (
        repeated["status"] != "no_changes"
        or repeated["history_sha256"] != post_validate["history_sha256"]
    ):
        raise MigrationError("repeat migration apply was not an idempotent no-op")
    return {
        "service": service,
        "runner_version": runner_version,
        "manifest_sha256": manifest_sha256,
        "history_sha256": repeated["history_sha256"],
        "pending": [],
        "status": "verified",
        "operations": [validated, applied, post_validate, repeated],
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--candidate", type=Path, required=True)
    parser.add_argument("--auth-runner-version", required=True)
    parser.add_argument("--core-runner-version", required=True)
    parser.add_argument("--run-id-prefix", required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    try:
        candidate = json.loads(args.candidate.read_text())
        results = {}
        for service, version in (
            ("auth", args.auth_runner_version),
            ("core", args.core_runner_version),
        ):
            migration = candidate["services"][service]["artifacts"]["migration"]
            results[service] = run_service(
                service,
                commit_sha=candidate["commit_sha"],
                manifest_sha256=migration["migration_manifest_sha256"],
                runner_version=version,
                run_id_prefix=args.run_id_prefix,
            )
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(results, indent=2, sort_keys=True) + "\n")
    except (
        OSError,
        KeyError,
        TypeError,
        json.JSONDecodeError,
        MigrationError,
    ) as error:
        print(f"migration verification failed; activation is blocked: {error}", file=sys.stderr)
        return 1
    print("Auth and Core migration histories verified.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
