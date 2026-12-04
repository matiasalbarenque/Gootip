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
        check=False,
        capture_output=True,
        text=True,
    )
    if result.returncode:
        raise ValueError("saved plan object could not be fetched")
    response = json.loads(result.stdout)
    if response.get("VersionId") != version_id:
        raise ValueError("saved plan object VersionId mismatch")


def verify_supplemental_review(
    supplement: dict,
    record: dict,
    record_path: Path,
    plan_path: Path,
    plan_json_path: Path,
    args: argparse.Namespace,
) -> None:
    plan_sha = review.sha256_file(plan_path)
    plan_json_sha = review.sha256_file(plan_json_path)
    expected = {
        "plan": {
            "key": args.plan_key,
            "version_id": args.plan_version_id,
            "sha256": plan_sha,
        },
        "plan_json": {
            "key": args.plan_json_key,
            "version_id": args.plan_json_version_id,
            "sha256": plan_json_sha,
        },
        "plan_record": {
            "key": args.record_key,
            "version_id": args.record_version_id,
            "sha256": review.sha256_file(record_path),
        },
        "state": {
            "bucket": "gootip-terraform-state-254234664925",
            "key": "gootip/dev/terraform.tfstate",
            "version_id": args.state_object_version,
            "lineage": args.state_lineage,
            "serial": args.state_serial,
        },
    }
    if any(
        not isinstance(supplement.get(field), dict)
        or any(supplement[field].get(key) != item for key, item in value.items())
        for field, value in expected.items()
    ):
        raise ValueError(
            "supplemental plan review does not match the approved artifacts"
        )
    if (
        record.get("plan_object_key") != args.plan_key
        or record.get("plan_object_version") != args.plan_version_id
        or record.get("plan_json_object_key") != args.plan_json_key
        or record.get("plan_json_object_version") != args.plan_json_version_id
        or record.get("plan_sha256") != plan_sha
    ):
        raise ValueError("review record does not bind the approved plan artifacts")


def verify_current_state(
    record: dict,
    supplement: dict,
    state_file: Path,
    s3_state_file: Path,
    object_version: str,
) -> None:
    state = json.loads(state_file.read_text())
    s3_state = json.loads(s3_state_file.read_text())
    expected = supplement["state"]
    if (
        state.get("lineage") != expected["lineage"]
        or state.get("serial") != expected["serial"]
        or s3_state.get("lineage") != expected["lineage"]
        or s3_state.get("serial") != expected["serial"]
        or review.sha256_file(s3_state_file) != expected["sha256"]
        or object_version != expected["version_id"]
    ):
        raise ValueError("Terraform state changed since the reviewed plan")
    if record.get("state_lineage") and (
        record.get("state_lineage") != expected["lineage"]
        or record.get("state_serial") != expected["serial"]
        or record.get("state_object_version") != expected["version_id"]
    ):
        raise ValueError("plan record and supplemental state identity differ")


def restore_db_config_artifact(
    record: dict, plan: dict, bucket: str, output_dir: Path, artifact_root: Path
) -> None:
    artifact = review.verify_db_config_artifact(record, plan)
    package = output_dir / "db-config-lambda.zip"
    get_exact_object(bucket, artifact["key"], artifact["version_id"], package)
    if review.sha256_file(package) != artifact["sha256"]:
        raise ValueError(
            "DB-config workspace artifact bytes do not match the saved plan"
        )
    destination = artifact_root / "gootip-db-config/lambda.zip"
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_bytes(package.read_bytes())
    destination.chmod(0o600)
    print(
        "Exact DB-config workspace package restored and verified against the saved plan."
    )


def fetch_and_verify(args: argparse.Namespace) -> None:
    args.output_dir.mkdir(mode=0o700, parents=True, exist_ok=True)
    plan = args.output_dir / "terraform.tfplan"
    record = args.output_dir / "plan-record.json"
    get_exact_object(args.bucket, args.plan_key, args.plan_version_id, plan)
    get_exact_object(args.bucket, args.record_key, args.record_version_id, record)
    saved_record = json.loads(record.read_text())
    plan_json = args.output_dir / "terraform-plan.json"
    if args.supplement_key:
        get_exact_object(
            args.bucket, args.plan_json_key, args.plan_json_version_id, plan_json
        )
        if review.sha256_file(plan_json) != args.plan_json_sha256:
            raise ValueError("saved plan JSON bytes do not match the approved digest")
        supplement_path = args.output_dir / "supplemental-review.json"
        get_exact_object(
            args.bucket,
            args.supplement_key,
            args.supplement_version_id,
            supplement_path,
        )
        if review.sha256_file(supplement_path) != args.supplement_sha256:
            raise ValueError(
                "supplemental review bytes do not match the approved digest"
            )
        supplement = json.loads(supplement_path.read_text())
        verify_supplemental_review(
            supplement, saved_record, record, plan, plan_json, args
        )
    elif saved_record.get("plan_json_sha256"):
        if (
            args.plan_json_key
            and saved_record.get("plan_json_object_key") != args.plan_json_key
        ):
            raise ValueError("plan record points to an unexpected plan JSON key")
        get_exact_object(
            args.bucket,
            saved_record["plan_json_object_key"],
            saved_record["plan_json_object_version"],
            plan_json,
        )
        if review.sha256_file(plan_json) != saved_record["plan_json_sha256"]:
            raise ValueError("saved plan JSON bytes do not match the reviewed digest")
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
    if saved_record.get("destructive_changes"):
        raise ValueError(
            "release plan contains deletes or replacements; apply is blocked"
        )
    if getattr(args, "artifact_root", None) is not None:
        restore_db_config_artifact(
            saved_record,
            json.loads(plan_json.read_text()),
            args.bucket,
            args.output_dir,
            args.artifact_root,
        )


def verify_state(args: argparse.Namespace) -> None:
    record = json.loads(args.record.read_text())
    if args.supplement:
        supplement = json.loads(args.supplement.read_text())
        verify_current_state(
            record,
            supplement,
            args.state_file,
            args.s3_state_file,
            args.state_object_version,
        )
        return

    state = json.loads(args.state_file.read_text())
    s3_state = json.loads(args.s3_state_file.read_text())
    if (
        record.get("state_lineage") != args.expected_state_lineage
        or record.get("state_serial") != args.expected_state_serial
        or record.get("state_object_version") != args.state_object_version
        or state.get("lineage") != args.expected_state_lineage
        or state.get("serial") != args.expected_state_serial
        or s3_state.get("lineage") != args.expected_state_lineage
        or s3_state.get("serial") != args.expected_state_serial
    ):
        raise ValueError(
            "Terraform state changed since the reviewed plan (identity mismatch)"
        )
    # State pull can reorder check results while reserializing an unchanged snapshot.
    for snapshot in (state, s3_state):
        checks = snapshot.get("check_results")
        if isinstance(checks, list):
            snapshot["check_results"] = sorted(
                checks, key=lambda check: json.dumps(check, sort_keys=True)
            )
    if s3_state != state:
        raise ValueError(
            "Terraform state changed since the reviewed plan (content mismatch)"
        )


def main() -> int:
    if sys.argv[1:2] == ["verify-state"]:
        parser = argparse.ArgumentParser()
        parser.add_argument("command")
        parser.add_argument("--record", type=Path, required=True)
        parser.add_argument("--supplement", type=Path)
        parser.add_argument("--state-file", type=Path, required=True)
        parser.add_argument("--s3-state-file", type=Path, required=True)
        parser.add_argument("--state-object-version", required=True)
        parser.add_argument("--expected-state-lineage", required=True)
        parser.add_argument("--expected-state-serial", type=int, required=True)
        args = parser.parse_args()
    else:
        parser = argparse.ArgumentParser()
        parser.add_argument("--bucket", required=True)
        parser.add_argument("--plan-key", required=True)
        parser.add_argument("--plan-version-id", required=True)
        parser.add_argument("--plan-sha256", required=True)
        parser.add_argument("--record-key", required=True)
        parser.add_argument("--record-version-id", required=True)
        parser.add_argument("--plan-json-key")
        parser.add_argument("--plan-json-version-id")
        parser.add_argument("--plan-json-sha256")
        parser.add_argument("--supplement-key")
        parser.add_argument("--supplement-version-id")
        parser.add_argument("--supplement-sha256")
        parser.add_argument("--state-lineage")
        parser.add_argument("--state-serial", type=int)
        parser.add_argument("--state-object-version")
        parser.add_argument("--expected-plan-id", required=True)
        parser.add_argument(
            "--expected-phase", choices=("prepare", "activate"), required=True
        )
        parser.add_argument("--expected-commit-sha", required=True)
        parser.add_argument("--candidate-key", required=True)
        parser.add_argument("--candidate-version-id", required=True)
        parser.add_argument("--candidate-sha256", required=True)
        parser.add_argument("--terraform-version", required=True)
        parser.add_argument("--provider-lock-sha256", required=True)
        parser.add_argument("--configuration-sha256", required=True)
        parser.add_argument("--approval-reference", required=True)
        parser.add_argument("--output-dir", type=Path, required=True)
        parser.add_argument("--artifact-root", type=Path)
        parser.add_argument("--now", required=True)
        args = parser.parse_args()
        if args.supplement_key and not all(
            (
                args.plan_json_key,
                args.plan_json_version_id,
                args.plan_json_sha256,
                args.supplement_version_id,
                args.supplement_sha256,
                args.state_lineage,
                args.state_serial is not None,
                args.state_object_version,
            )
        ):
            parser.error("supplemented review requires all JSON and state identities")
    try:
        if getattr(args, "command", None) == "verify-state":
            verify_state(args)
        else:
            fetch_and_verify(args)
    except (OSError, ValueError, json.JSONDecodeError, review.PlanReviewError) as error:
        print(
            f"saved plan verification failed; apply is blocked: {error}",
            file=sys.stderr,
        )
        return 1
    print(
        "Terraform state identity verified."
        if getattr(args, "command", None) == "verify-state"
        else "Exact, unexpired, candidate-bound saved plan and supplement verified."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
