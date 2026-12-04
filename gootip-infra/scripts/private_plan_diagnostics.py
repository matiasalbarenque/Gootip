"""Store Terraform failure output only in the private, expiring plan prefix."""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
from pathlib import Path

BUCKET = "gootip-deployment-artifacts-254234664925"
ACCOUNT_ID = "254234664925"
PLAN_ID_RE = re.compile(r"^[A-Za-z0-9._-]{1,80}$")
RUN_ID_RE = re.compile(r"^[0-9]+$")
PHASES = {"adoption", "prepare", "activate"}
STAGES = {"init", "plan", "show"}


class DiagnosticUploadError(ValueError):
    pass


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
    if not log_file.is_file():
        raise DiagnosticUploadError("private Terraform diagnostic is unavailable")
    key = diagnostic_key(plan_id, run_id, phase, stage)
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
    if result.returncode:
        raise DiagnosticUploadError("private Terraform diagnostic upload failed")
    try:
        version_id = json.loads(result.stdout).get("VersionId")
    except (json.JSONDecodeError, AttributeError) as error:
        raise DiagnosticUploadError(
            "private Terraform diagnostic upload was not versioned"
        ) from error
    if not version_id or version_id == "null":
        raise DiagnosticUploadError(
            "private Terraform diagnostic upload was not versioned"
        )
    summary_path = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary_path:
        with Path(summary_path).open("a", encoding="utf-8") as summary:
            summary.write(
                "Private Terraform diagnostic captured (expires after 24 hours).\n"
                f"- Location: `s3://{BUCKET}/{key}`\n"
                f"- Version ID: `{version_id}`\n"
            )
    return key, version_id


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--log-file", type=Path, required=True)
    parser.add_argument("--plan-id", required=True)
    parser.add_argument("--run-id", required=True)
    parser.add_argument("--phase", choices=sorted(PHASES), required=True)
    parser.add_argument("--stage", choices=sorted(STAGES), required=True)
    args = parser.parse_args()
    try:
        upload_diagnostic(
            args.log_file,
            plan_id=args.plan_id,
            run_id=args.run_id,
            phase=args.phase,
            stage=args.stage,
        )
    except (OSError, DiagnosticUploadError) as error:
        print(f"{error}; private details withheld.", file=sys.stderr)
        return 1
    print("Private Terraform diagnostic captured; 24-hour cleanup applies.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
