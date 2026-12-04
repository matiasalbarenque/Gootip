#!/usr/bin/env python3
"""Create sanitized review metadata and verify an exact saved Terraform plan."""

from __future__ import annotations

import argparse
import base64
import hashlib
import json
import re
import subprocess
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
COMMIT_RE = re.compile(r"^[0-9a-f]{40}$")
PLAN_ID_RE = re.compile(r"^[A-Za-z0-9._-]{1,100}$")
MAX_PLAN_AGE = timedelta(hours=24)


class PlanReviewError(ValueError):
    pass


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def configuration_sha256(repo_root: Path) -> str:
    files = subprocess.run(
        ["git", "-C", str(repo_root), "ls-files", "-z", "gootip-infra"],
        check=True,
        capture_output=True,
    ).stdout.split(b"\0")
    digest = hashlib.sha256()
    for raw in sorted(item for item in files if item):
        relative = Path(raw.decode())
        if relative.suffix == ".tf" or relative.name == ".terraform.lock.hcl":
            digest.update(relative.as_posix().encode())
            digest.update(b"\0")
            digest.update((repo_root / relative).read_bytes())
            digest.update(b"\0")
    return digest.hexdigest()


def parse_time(value: str) -> datetime:
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as error:
        raise PlanReviewError("invalid plan timestamp") from error
    if parsed.tzinfo is None:
        raise PlanReviewError("plan timestamps must include a timezone")
    return parsed.astimezone(UTC)


def contains_true(value: Any) -> bool:
    if value is True:
        return True
    if isinstance(value, dict):
        return any(contains_true(child) for child in value.values())
    if isinstance(value, list):
        return any(contains_true(child) for child in value)
    return False


def sensitive_change(
    before: Any,
    after: Any,
    before_sensitive: Any,
    after_sensitive: Any,
    after_unknown: Any,
) -> bool:
    if before_sensitive is True or after_sensitive is True:
        return before != after or contains_true(after_unknown)

    maps = (before, after, before_sensitive, after_sensitive, after_unknown)
    if any(isinstance(value, dict) for value in maps):
        keys = set()
        for value in maps:
            if isinstance(value, dict):
                keys.update(value)
        return any(
            sensitive_change(
                before.get(key) if isinstance(before, dict) else None,
                after.get(key) if isinstance(after, dict) else None,
                before_sensitive.get(key)
                if isinstance(before_sensitive, dict)
                else None,
                after_sensitive.get(key) if isinstance(after_sensitive, dict) else None,
                after_unknown.get(key) if isinstance(after_unknown, dict) else None,
            )
            for key in keys
        )

    if any(isinstance(value, list) for value in maps):
        length = max(
            (len(value) for value in maps if isinstance(value, list)), default=0
        )
        return any(
            sensitive_change(
                before[index]
                if isinstance(before, list) and index < len(before)
                else None,
                after[index]
                if isinstance(after, list) and index < len(after)
                else None,
                before_sensitive[index]
                if isinstance(before_sensitive, list) and index < len(before_sensitive)
                else None,
                after_sensitive[index]
                if isinstance(after_sensitive, list) and index < len(after_sensitive)
                else None,
                after_unknown[index]
                if isinstance(after_unknown, list) and index < len(after_unknown)
                else None,
            )
            for index in range(length)
        )
    return False


def summarize_plan(plan: dict) -> dict:
    counts = {"create": 0, "update": 0, "delete": 0, "replace": 0}
    sensitive = False
    destructive = False

    for resource in plan.get("resource_changes", []):
        change = resource.get("change", {})
        actions = change.get("actions", [])
        if actions in ([], ["no-op"], ["read"]):
            continue
        is_replace = "create" in actions and "delete" in actions
        if is_replace:
            counts["replace"] += 1
        elif actions == ["create"]:
            counts["create"] += 1
        elif actions == ["update"]:
            counts["update"] += 1
        elif actions == ["delete"]:
            counts["delete"] += 1
        else:
            raise PlanReviewError("Terraform plan contains an unsupported action set")

        destructive = destructive or "delete" in actions
        sensitive = sensitive or sensitive_change(
            change.get("before"),
            change.get("after"),
            change.get("before_sensitive"),
            change.get("after_sensitive"),
            change.get("after_unknown"),
        )

    for change in plan.get("output_changes", {}).values():
        if change.get("actions", []) not in ([], ["no-op"]):
            sensitive = sensitive or contains_true(change.get("after_sensitive"))
    return {
        "counts": counts,
        "sensitive_changes": sensitive,
        "destructive_changes": destructive,
    }


def verify_db_config_artifact(record: dict, plan: dict) -> dict:
    artifact = record.get("db_config_artifact")
    expected_key = record["plan_object_key"].rsplit("/", 1)[0] + "/db-config-lambda.zip"
    if (
        not isinstance(artifact, dict)
        or artifact.get("key") != expected_key
        or not isinstance(artifact.get("version_id"), str)
        or artifact["version_id"] in ("", "null")
        or not SHA256_RE.fullmatch(str(artifact.get("sha256", "")))
    ):
        raise PlanReviewError("missing or invalid exact DB-config workspace artifact")
    resources = [
        resource
        for resource in plan.get("resource_changes", [])
        if resource.get("address") == "aws_lambda_function.gootip_db_config[0]"
    ]
    expected_hash = base64.b64encode(bytes.fromhex(artifact["sha256"])).decode()
    if (
        len(resources) != 1
        or resources[0].get("change", {}).get("after", {}).get("source_code_hash")
        != expected_hash
    ):
        raise PlanReviewError(
            "DB-config workspace artifact does not match the saved plan"
        )
    return artifact


def create_review_record(args: argparse.Namespace) -> tuple[dict, str]:
    if not PLAN_ID_RE.fullmatch(args.plan_id):
        raise PlanReviewError("invalid plan identity")
    if not COMMIT_RE.fullmatch(args.commit_sha):
        raise PlanReviewError("invalid commit identity")
    if not SHA256_RE.fullmatch(args.provider_lock_sha256):
        raise PlanReviewError("invalid provider lock digest")
    if not SHA256_RE.fullmatch(args.configuration_sha256):
        raise PlanReviewError("invalid configuration digest")
    if not re.fullmatch(r"[0-9]{12}", args.account_id):
        raise PlanReviewError("invalid account identity")
    if args.region != "us-east-2":
        raise PlanReviewError("unexpected deployment region")
    if (
        not args.plan_object_key.startswith("plans/")
        or ".." in Path(args.plan_object_key).parts
    ):
        raise PlanReviewError("invalid private plan object key")
    if not args.plan_object_version or args.plan_object_version == "None":
        raise PlanReviewError("missing private plan object version")
    phase = args.phase
    if phase not in {"adoption", "prepare", "activate"}:
        raise PlanReviewError("unsupported plan phase")
    candidate_key = getattr(args, "candidate_record_key", None)
    candidate_version = getattr(args, "candidate_record_version", None)
    candidate_sha = getattr(args, "candidate_record_sha256", None)
    candidate_values = (candidate_key, candidate_version, candidate_sha)
    if phase == "adoption":
        if any(candidate_values):
            raise PlanReviewError("adoption plans cannot bind a release candidate")
    elif (
        not all(candidate_values)
        or not candidate_key.startswith("releases/dev/candidates/")
        or not candidate_version
        or candidate_version == "null"
        or not SHA256_RE.fullmatch(str(candidate_sha))
        or not candidate_key.endswith(f"/{candidate_sha}.json")
    ):
        raise PlanReviewError(
            "release plans require the exact candidate key, VersionId, and SHA-256"
        )

    created = parse_time(args.created_at)
    expires = parse_time(args.expires_at)
    if expires <= created or expires - created > MAX_PLAN_AGE:
        raise PlanReviewError("plan expiry must be within 24 hours")

    plan = json.loads(args.plan_json.read_text())
    if not isinstance(plan, dict):
        raise PlanReviewError("invalid Terraform plan JSON")
    if not isinstance(args.state_lineage, str) or not args.state_lineage:
        raise PlanReviewError("missing Terraform state lineage")
    if not isinstance(args.state_serial, int) or args.state_serial < 0:
        raise PlanReviewError("invalid Terraform state serial")
    if args.state_object_version in (None, "", "None", "null"):
        raise PlanReviewError("missing Terraform state object version")
    summary = summarize_plan(plan)
    plan_sha = sha256_file(args.plan_file)
    plan_json_sha = sha256_file(args.plan_json)
    private_summary = {
        "plan_id": args.plan_id,
        "phase": args.phase,
        "commit_sha": args.commit_sha,
        "aws_account_id": args.account_id,
        "region": args.region,
        "terraform_version": args.terraform_version,
        "provider_lock_sha256": args.provider_lock_sha256,
        "configuration_sha256": args.configuration_sha256,
        "plan_sha256": plan_sha,
        "plan_json_sha256": plan_json_sha,
        "plan_object_key": args.plan_object_key,
        "plan_object_version": args.plan_object_version,
        "plan_json_object_key": args.plan_json_object_key,
        "plan_json_object_version": args.plan_json_object_version,
        "state_lineage": args.state_lineage,
        "state_serial": args.state_serial,
        "state_object_version": args.state_object_version,
        "created_at": created.isoformat().replace("+00:00", "Z"),
        "expires_at": expires.isoformat().replace("+00:00", "Z"),
        "resource_actions": summary["counts"],
        "sensitive_changes": summary["sensitive_changes"],
        "destructive_changes": summary["destructive_changes"],
        "release_manifest_sha256": args.release_manifest_sha256,
        "artifact_sha256": args.artifact_sha256,
        "candidate_record_key": candidate_key,
        "candidate_record_version": candidate_version,
        "candidate_record_sha256": candidate_sha,
        "approval_reference": None,
    }
    if getattr(args, "db_config_artifact_key", None):
        private_summary["db_config_artifact"] = {
            "key": args.db_config_artifact_key,
            "version_id": args.db_config_artifact_version,
            "sha256": args.db_config_artifact_sha256,
        }
        verify_db_config_artifact(private_summary, plan)
    summary_payload = json.dumps(
        private_summary, sort_keys=True, separators=(",", ":")
    ).encode()
    private_summary["summary_sha256"] = hashlib.sha256(summary_payload).hexdigest()

    public = (
        f"### Private Terraform plan: `{args.plan_id}`\n\n"
        f"- Phase: `{args.phase}`\n"
        f"- Commit: `{args.commit_sha}`\n"
        f"- Plan SHA-256: `{plan_sha}`\n"
        f"- Expires: `{private_summary['expires_at']}` (maximum 24 hours)\n"
        + (f"- Candidate SHA-256: `{candidate_sha}`\n" if candidate_sha else "")
        + (
            f"- Actions: {summary['counts']['create']} create, "
            f"{summary['counts']['update']} update, "
            f"{summary['counts']['delete']} delete, "
            f"{summary['counts']['replace']} replace\n"
            f"- Sensitive changes: `{'yes' if summary['sensitive_changes'] else 'no'}`\n"
            f"- Destructive changes: `{'yes' if summary['destructive_changes'] else 'no'}`\n\n"
            "The full binary plan and machine-readable review data are stored in the "
            "private plan bucket. This workflow does not apply the plan. Approval must "
            "identify this exact plan digest; sensitive or destructive changes also "
            "require explicit authorization tied to the digest.\n"
        )
    )
    return private_summary, public


def verify_plan(args: argparse.Namespace) -> None:
    try:
        record = json.loads(args.record.read_text())
    except (OSError, json.JSONDecodeError) as error:
        raise PlanReviewError("cannot read plan review record") from error
    required = {
        "plan_id": args.expected_plan_id,
        "phase": args.expected_phase,
        "commit_sha": args.expected_commit_sha,
        "aws_account_id": args.expected_account_id,
        "region": args.expected_region,
        "terraform_version": args.expected_terraform_version,
        "provider_lock_sha256": args.expected_provider_lock_sha256,
        "configuration_sha256": args.expected_configuration_sha256,
        "plan_sha256": args.expected_plan_sha256,
    }
    for field in (
        "candidate_record_key",
        "candidate_record_version",
        "candidate_record_sha256",
        "plan_object_key",
        "plan_object_version",
    ):
        expected = getattr(args, f"expected_{field}", None)
        if expected is not None:
            required[field] = expected
    if any(record.get(key) != value for key, value in required.items()):
        raise PlanReviewError("plan review identity does not match apply context")
    if not SHA256_RE.fullmatch(str(record.get("plan_sha256", ""))):
        raise PlanReviewError("invalid plan digest in review record")
    if "plan_json_sha256" in record and not SHA256_RE.fullmatch(
        str(record["plan_json_sha256"])
    ):
        raise PlanReviewError("invalid plan JSON digest in review record")
    if any(
        field in record
        for field in ("state_lineage", "state_serial", "state_object_version")
    ) and (
        not isinstance(record.get("state_lineage"), str)
        or not record["state_lineage"]
        or not isinstance(record.get("state_serial"), int)
        or record["state_serial"] < 0
        or record.get("state_object_version") in (None, "", "None", "null")
    ):
        raise PlanReviewError("invalid Terraform state identity in review record")
    if sha256_file(args.plan_file) != record["plan_sha256"]:
        raise PlanReviewError("saved plan bytes do not match the reviewed digest")
    now = parse_time(args.now)
    created = parse_time(str(record.get("created_at", "")))
    expires = parse_time(str(record.get("expires_at", "")))
    if expires <= now or expires <= created or expires - created > MAX_PLAN_AGE:
        raise PlanReviewError("saved plan is expired or has an invalid validity window")
    if args.for_apply:
        if not args.approval_reference:
            raise PlanReviewError("apply requires a recorded approval reference")
        if (
            record.get("sensitive_changes") or record.get("destructive_changes")
        ) and args.risk_approved_plan_sha256 != record["plan_sha256"]:
            raise PlanReviewError(
                "sensitive or destructive plan requires explicit digest-bound authorization"
            )
    print("Exact saved plan verified.")


def parser() -> argparse.ArgumentParser:
    root = argparse.ArgumentParser()
    commands = root.add_subparsers(dest="command", required=True)
    config_hash = commands.add_parser("configuration-hash")
    config_hash.add_argument("--repo-root", type=Path, required=True)

    summarize = commands.add_parser("summarize")
    summarize.add_argument("--plan-id", required=True)
    summarize.add_argument("--phase", required=True)
    summarize.add_argument("--commit-sha", required=True)
    summarize.add_argument("--account-id", required=True)
    summarize.add_argument("--region", required=True)
    summarize.add_argument("--terraform-version", required=True)
    summarize.add_argument("--provider-lock-sha256", required=True)
    summarize.add_argument("--configuration-sha256", required=True)
    summarize.add_argument("--plan-object-key", required=True)
    summarize.add_argument("--plan-object-version", required=True)
    summarize.add_argument("--plan-json-object-key", required=True)
    summarize.add_argument("--plan-json-object-version", required=True)
    summarize.add_argument("--created-at", required=True)
    summarize.add_argument("--expires-at", required=True)
    summarize.add_argument("--state-lineage", required=True)
    summarize.add_argument("--state-serial", type=int, required=True)
    summarize.add_argument("--state-object-version", required=True)
    summarize.add_argument("--plan-file", type=Path, required=True)
    summarize.add_argument("--plan-json", type=Path, required=True)
    summarize.add_argument("--record-output", type=Path, required=True)
    summarize.add_argument("--summary-output", type=Path, required=True)
    summarize.add_argument("--release-manifest-sha256")
    summarize.add_argument("--artifact-sha256")
    summarize.add_argument("--candidate-record-key")
    summarize.add_argument("--candidate-record-version")
    summarize.add_argument("--candidate-record-sha256")
    summarize.add_argument("--db-config-artifact-key")
    summarize.add_argument("--db-config-artifact-version")
    summarize.add_argument("--db-config-artifact-sha256")

    verify = commands.add_parser("verify")
    verify.add_argument("--plan-file", type=Path, required=True)
    verify.add_argument("--record", type=Path, required=True)
    verify.add_argument("--expected-plan-id", required=True)
    verify.add_argument("--expected-phase", required=True)
    verify.add_argument("--expected-commit-sha", required=True)
    verify.add_argument("--expected-account-id", required=True)
    verify.add_argument("--expected-region", required=True)
    verify.add_argument("--expected-terraform-version", required=True)
    verify.add_argument("--expected-provider-lock-sha256", required=True)
    verify.add_argument("--expected-configuration-sha256", required=True)
    verify.add_argument("--expected-plan-sha256", required=True)
    verify.add_argument("--expected-candidate-record-key")
    verify.add_argument("--expected-candidate-record-version")
    verify.add_argument("--expected-candidate-record-sha256")
    verify.add_argument("--expected-plan-object-key")
    verify.add_argument("--expected-plan-object-version")
    verify.add_argument("--now", default=datetime.now(UTC).isoformat())
    verify.add_argument("--for-apply", action="store_true")
    verify.add_argument("--approval-reference")
    verify.add_argument("--risk-approved-plan-sha256")
    return root


def main() -> int:
    args = parser().parse_args()
    try:
        if args.command == "configuration-hash":
            print(configuration_sha256(args.repo_root.resolve()))
        elif args.command == "summarize":
            record, public = create_review_record(args)
            args.record_output.parent.mkdir(parents=True, exist_ok=True)
            args.summary_output.parent.mkdir(parents=True, exist_ok=True)
            args.record_output.write_text(f"{json.dumps(record, indent=2)}\n")
            args.summary_output.write_text(public)
        else:
            verify_plan(args)
    except (
        OSError,
        json.JSONDecodeError,
        subprocess.CalledProcessError,
        PlanReviewError,
    ):
        print(
            "Terraform plan review failed; private details were not written to logs.",
            file=sys.stderr,
        )
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
