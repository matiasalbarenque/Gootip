"""Download an exact saved plan and validate its private review record."""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

import deployment_plan_review as review


def get_exact_object(bucket: str, key: str, version_id: str, destination: Path) -> None:
    result = subprocess.run(
        [
            "aws",
            "s3api",
            "get-object",
            "--bucket",
            bucket,
            "--key",
            key,
            "--version-id",
            version_id,
            "--expected-bucket-owner",
            "254234664925",
            str(destination),
            "--region",
            "us-east-2",
            "--output",
            "json",
        ],
        capture_output=True,
        text=True,
    )
    if result.returncode:
        raise ValueError("saved plan object could not be fetched")
    response = json.loads(result.stdout)
    if response.get("VersionId") != version_id:
        raise ValueError("saved plan object VersionId mismatch")


def fetch_and_verify(args: argparse.Namespace) -> None:
    args.output_dir.mkdir(mode=0o700, parents=True, exist_ok=True)
    plan = args.output_dir / "terraform.tfplan"
    record = args.output_dir / "plan-record.json"
    get_exact_object(args.bucket, args.plan_key, args.plan_version_id, plan)
    get_exact_object(args.bucket, args.record_key, args.record_version_id, record)
    verify_args = argparse.Namespace(
        plan_file=plan,
        record=record,
        expected_plan_id=args.expected_plan_id,
        expected_phase=args.expected_phase,
        expected_commit_sha=args.expected_commit_sha,
        expected_account_id="254234664925",
        expected_region="us-east-2",
        expected_terraform_version=args.terraform_version,
        expected_provider_lock_sha256=args.provider_lock_sha256,
        expected_configuration_sha256=args.configuration_sha256,
        expected_plan_sha256=args.plan_sha256,
        expected_candidate_record_key=args.candidate_key,
        expected_candidate_record_version=args.candidate_version_id,
        expected_candidate_record_sha256=args.candidate_sha256,
        expected_plan_object_key=args.plan_key,
        expected_plan_object_version=args.plan_version_id,
        now=args.now,
        for_apply=True,
        approval_reference=args.approval_reference,
        risk_approved_plan_sha256=None,
    )
    review.verify_plan(verify_args)
    saved_record = json.loads(record.read_text())
    if saved_record.get("destructive_changes"):
        raise ValueError("release plan contains deletes or replacements; apply is blocked")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--bucket", required=True)
    parser.add_argument("--plan-key", required=True)
    parser.add_argument("--plan-version-id", required=True)
    parser.add_argument("--plan-sha256", required=True)
    parser.add_argument("--record-key", required=True)
    parser.add_argument("--record-version-id", required=True)
    parser.add_argument("--expected-plan-id", required=True)
    parser.add_argument("--expected-phase", choices=("prepare", "activate"), required=True)
    parser.add_argument("--expected-commit-sha", required=True)
    parser.add_argument("--candidate-key", required=True)
    parser.add_argument("--candidate-version-id", required=True)
    parser.add_argument("--candidate-sha256", required=True)
    parser.add_argument("--terraform-version", required=True)
    parser.add_argument("--provider-lock-sha256", required=True)
    parser.add_argument("--configuration-sha256", required=True)
    parser.add_argument("--approval-reference", required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--now", required=True)
    args = parser.parse_args()
    try:
        fetch_and_verify(args)
    except (OSError, ValueError, json.JSONDecodeError, review.PlanReviewError) as error:
        print(f"saved plan verification failed; apply is blocked: {error}", file=sys.stderr)
        return 1
    print("Exact, unexpired, candidate-bound saved plan verified.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
