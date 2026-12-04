"""Store Terraform failure output only in the private plan prefix."""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

BUCKET = "gootip-deployment-artifacts-254234664925"
ACCOUNT_ID = "254234664925"
PLAN_ID_RE = re.compile(r"^[A-Za-z0-9._-]{1,80}$")
RUN_ID_RE = re.compile(r"^[0-9]+$")
PHASES = {"adoption", "prepare", "activate"}
STAGES = {"init", "plan", "show", "scope"}
AWS_ERROR_CODE_RE = re.compile(r"\bAn error occurred \(([A-Za-z0-9]+)\)")


class DiagnosticUploadError(ValueError):
    def __init__(
        self,
        message: str,
        *,
        key: str | None = None,
        status: str = "failed",
        version_id: str | None = None,
        aws_error_code: str | None = None,
    ) -> None:
        super().__init__(message)
        self.key = key
        self.status = status
        self.version_id = version_id
        self.aws_error_code = aws_error_code


def _aws_error_code(stderr: str) -> str | None:
    match = AWS_ERROR_CODE_RE.search(stderr)
    return match.group(1) if match else None


def diagnostic_key(plan_id: str, run_id: str, phase: str, stage: str) -> str:
    if (
        not PLAN_ID_RE.fullmatch(plan_id)
        or not RUN_ID_RE.fullmatch(run_id)
        or phase not in PHASES
        or stage not in STAGES
    ):
        raise DiagnosticUploadError("invalid private diagnostic identity")
    return f"plans/{plan_id}/{run_id}/{phase}/terraform-{stage}-diagnostic.log"


def upload_diagnostic(
    log_file: Path,
    *,
    plan_id: str,
    run_id: str,
    phase: str,
    stage: str,
) -> tuple[str, str]:
    key = diagnostic_key(plan_id, run_id, phase, stage)
    if not log_file.is_file():
        raise DiagnosticUploadError(
            "private Terraform diagnostic is unavailable",
            key=key,
            status="not_uploaded",
        )
    try:
        result = subprocess.run(
            [
                "aws",
                "s3api",
                "put-object",
                "--bucket",
                BUCKET,
                "--key",
                key,
                "--body",
                str(log_file),
                "--expected-bucket-owner",
                ACCOUNT_ID,
                "--server-side-encryption",
                "AES256",
                "--content-type",
                "text/plain",
                "--region",
                "us-east-2",
                "--output",
                "json",
            ],
            capture_output=True,
            text=True,
        )
    except OSError as error:
        raise DiagnosticUploadError(
            "private Terraform diagnostic upload could not be started",
            key=key,
            status="upload_failed",
        ) from error
    if result.returncode:
        raise DiagnosticUploadError(
            "private Terraform diagnostic upload failed",
            key=key,
            status="upload_failed",
            aws_error_code=_aws_error_code(result.stderr),
        )
    try:
        version_id = json.loads(result.stdout).get("VersionId")
    except (json.JSONDecodeError, AttributeError) as error:
        raise DiagnosticUploadError(
            "private Terraform diagnostic upload was not versioned",
            key=key,
            status="uploaded_unverified",
        ) from error
    if not version_id or version_id == "null":
        raise DiagnosticUploadError(
            "private Terraform diagnostic upload was not versioned",
            key=key,
            status="uploaded_unverified",
        )
    try:
        verification = subprocess.run(
            [
                "aws",
                "s3api",
                "head-object",
                "--bucket",
                BUCKET,
                "--key",
                key,
                "--expected-bucket-owner",
                ACCOUNT_ID,
                "--region",
                "us-east-2",
                "--output",
                "json",
            ],
            capture_output=True,
            text=True,
        )
    except OSError as error:
        raise DiagnosticUploadError(
            "private Terraform diagnostic verification could not be started",
            key=key,
            status="uploaded_unverified",
            version_id=version_id,
        ) from error
    if verification.returncode:
        raise DiagnosticUploadError(
            "private Terraform diagnostic upload could not be verified",
            key=key,
            status="uploaded_unverified",
            version_id=version_id,
            aws_error_code=_aws_error_code(verification.stderr),
        )
    try:
        metadata = json.loads(verification.stdout)
    except (json.JSONDecodeError, AttributeError) as error:
        raise DiagnosticUploadError(
            "private Terraform diagnostic verification response was invalid",
            key=key,
            status="uploaded_unverified",
            version_id=version_id,
        ) from error
    try:
        expected_size = log_file.stat().st_size
    except OSError as error:
        raise DiagnosticUploadError(
            "private Terraform diagnostic upload could not be verified",
            key=key,
            status="uploaded_unverified",
            version_id=version_id,
        ) from error
    if (
        metadata.get("VersionId") != version_id
        or metadata.get("ContentLength") != expected_size
        or metadata.get("ServerSideEncryption") != "AES256"
    ):
        raise DiagnosticUploadError(
            "private Terraform diagnostic upload verification did not match",
            key=key,
            status="uploaded_unverified",
            version_id=version_id,
        )
    return key, version_id


def _result_record(
    *,
    key: str | None,
    status: str,
    version_id: str | None,
    aws_error_code: str | None = None,
) -> dict[str, str | None]:
    return {
        "key": key,
        "status": status,
        "version_id": version_id,
        "aws_error_code": aws_error_code,
    }


def _print_result(record: dict[str, str | None]) -> None:
    print(json.dumps(record, separators=(",", ":")))


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--log-file", type=Path, required=True)
    parser.add_argument("--plan-id", required=True)
    parser.add_argument("--run-id", required=True)
    parser.add_argument("--phase", choices=sorted(PHASES), required=True)
    parser.add_argument("--stage", choices=sorted(STAGES), required=True)
    args = parser.parse_args()
    key = None
    try:
        key = diagnostic_key(args.plan_id, args.run_id, args.phase, args.stage)
        key, version_id = upload_diagnostic(
            args.log_file,
            plan_id=args.plan_id,
            run_id=args.run_id,
            phase=args.phase,
            stage=args.stage,
        )
    except DiagnosticUploadError as error:
        _print_result(
            _result_record(
                key=error.key or key,
                status=error.status,
                version_id=error.version_id,
                aws_error_code=error.aws_error_code,
            )
        )
        print(
            "Private Terraform diagnostic capture failed; details withheld.",
            file=sys.stderr,
        )
        return 1
    except OSError:
        _print_result(
            _result_record(
                key=key,
                status="upload_unverified",
                version_id=None,
            )
        )
        print(
            "Private Terraform diagnostic capture failed; details withheld.",
            file=sys.stderr,
        )
        return 1
    _print_result(_result_record(key=key, status="verified", version_id=version_id))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
