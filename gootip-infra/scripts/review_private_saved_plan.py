"""Read and summarize only the approved run's saved prepare-plan objects."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import subprocess
import sys
import tempfile
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import deployment_plan_review as review

BUCKET = "gootip-deployment-artifacts-254234664925"
STABLE_ALIASES = {
    "aws_lambda_alias.gootip_auth_stable[0]",
    "aws_lambda_alias.gootip_core_stable[0]",
}
APPLICATION_FUNCTIONS = {
    "aws_lambda_function.gootip_auth[0]",
    "aws_lambda_function.gootip_core[0]",
}
APPLICATION_CODE_PUBLICATION_FIELDS = {
    "last_modified",
    "qualified_arn",
    "qualified_invoke_arn",
    "source_code_hash",
    "version",
}


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def modified_fields(before: Any, after: Any, prefix: str = "") -> list[str]:
    if isinstance(before, dict) and isinstance(after, dict):
        fields = []
        for key in sorted(set(before) | set(after)):
            path = f"{prefix}.{key}" if prefix else key
            fields.extend(modified_fields(before.get(key), after.get(key), path))
        return fields
    if isinstance(before, list) and isinstance(after, list):
        return [] if before == after else [prefix]
    return [] if before == after else [prefix]


def verify_artifact_links(
    record: dict[str, Any],
    plan_key: str,
    plan_version: str,
    plan_sha256: str,
    json_key: str,
    json_version: str,
    json_sha256: str,
    expected: argparse.Namespace,
) -> None:
    expected_artifacts = {
        "plan_object_key": plan_key,
        "plan_object_version": plan_version,
        "plan_sha256": plan_sha256,
        "plan_json_object_key": json_key,
        "plan_json_object_version": json_version,
        "plan_json_sha256": json_sha256,
    }
    if any(record.get(key) != value for key, value in expected_artifacts.items()):
        raise ValueError("saved plan artifacts are not linked by the review record")
    if (
        record.get("plan_id") != f"{expected.plan_name}-{expected.run_id}"
        or record.get("phase") != getattr(expected, "phase", "prepare")
        or record.get("commit_sha") != expected.commit
        or record.get("candidate_record_key") != expected.candidate_key
        or record.get("candidate_record_version") != expected.candidate_version
        or record.get("candidate_record_sha256") != expected.candidate_sha256
    ):
        raise ValueError("review record does not match the authorized candidate")


def read_exact_object(key: str, destination: Path) -> tuple[str, str]:
    common = [
        "aws",
        "s3api",
        "head-object",
        "--bucket",
        BUCKET,
        "--key",
        key,
        "--expected-bucket-owner",
        "254234664925",
        "--region",
        "us-east-2",
        "--output",
        "json",
    ]
    head = json.loads(
        subprocess.run(common, check=True, capture_output=True, text=True).stdout
    )
    version = head.get("VersionId")
    if not isinstance(version, str) or not version or version == "null":
        raise ValueError("saved object is not versioned")
    if head.get("ServerSideEncryption") != "AES256":
        raise ValueError("saved object encryption metadata is unexpected")
    result = subprocess.run(
        [
            "aws",
            "s3api",
            "get-object",
            "--bucket",
            BUCKET,
            "--key",
            key,
            "--expected-bucket-owner",
            "254234664925",
            "--region",
            "us-east-2",
            str(destination),
            "--output",
            "json",
        ],
        check=True,
        capture_output=True,
        text=True,
    )
    response = json.loads(result.stdout)
    if response.get("VersionId") != version:
        raise ValueError("downloaded object VersionId mismatch")
    return version, sha256(destination)


def safe_summary(
    plan: dict[str, Any],
    record: dict[str, Any],
    object_proofs: dict[str, tuple[str, str]],
    *,
    phase: str = "prepare",
) -> str:
    if phase not in {"prepare", "activate"}:
        raise ValueError("unsupported saved plan review phase")
    changes = []
    by_address = {
        item.get("address"): item.get("change", {})
        for item in plan.get("resource_changes", [])
        if isinstance(item, dict)
    }
    for address, change in sorted(by_address.items()):
        actions = change.get("actions", [])
        if actions in ([], ["no-op"], ["read"]):
            continue
        fields = modified_fields(change.get("before"), change.get("after"))
        changes.append(
            f"- `{address}`: `{', '.join(actions)}`; modified fields: "
            f"{', '.join(f'`{field}`' for field in fields) or 'none'}."
        )

    scope_lines: list[str] = []
    if phase == "activate":
        stable_aliases = []
        for address in sorted(STABLE_ALIASES):
            change = by_address.get(address)
            if not isinstance(change, dict):
                raise ValueError("stable alias activation could not be verified")
            if (
                change.get("actions") == ["no-op"]
                and change.get("before") == change.get("after")
            ):
                stable_aliases.append(f"`{address}` unchanged")
                continue
            fields = modified_fields(change.get("before"), change.get("after"))
            if (
                change.get("actions") != ["update"]
                or fields != ["function_version"]
            ):
                raise ValueError("stable alias activation exceeds version update")
            stable_aliases.append(
                f"`{address}` update (modified fields: `function_version`)"
            )
        for address, change in by_address.items():
            actions = change.get("actions", [])
            if actions in ([], ["no-op"], ["read"]):
                continue
            if address not in STABLE_ALIASES:
                raise ValueError("activation plan exceeds stable alias scope")
        unchanged_applications = []
        for address in sorted(APPLICATION_FUNCTIONS):
            change = by_address.get(address)
            if (
                not isinstance(change, dict)
                or change.get("actions") != ["no-op"]
                or change.get("before") != change.get("after")
            ):
                raise ValueError(
                    "application functions must remain unchanged during activation"
                )
            unchanged_applications.append(f"`{address}`")
        scope_lines = [
            "- Stable alias activation: " + "; ".join(stable_aliases) + ".",
            "- Application functions unchanged: "
            + ", ".join(unchanged_applications)
            + ".",
        ]
    else:
        unchanged_aliases = []
        for address in sorted(STABLE_ALIASES):
            change = by_address.get(address)
            if (
                not isinstance(change, dict)
                or change.get("actions") != ["no-op"]
                or change.get("before") != change.get("after")
            ):
                raise ValueError("stable alias preservation could not be verified")
            unchanged_aliases.append(f"`{address}`")

        unchanged_applications = []
        code_publications = []
        for address in sorted(APPLICATION_FUNCTIONS):
            change = by_address.get(address)
            if not isinstance(change, dict):
                raise ValueError(
                    "stable application preservation could not be verified"
                )
            if (
                change.get("actions") == ["no-op"]
                and change.get("before") == change.get("after")
            ):
                unchanged_applications.append(f"`{address}`")
                continue
            fields = set(modified_fields(change.get("before"), change.get("after")))
            if (
                change.get("actions") != ["update"]
                or not fields
                or "source_code_hash" not in fields
                or not fields <= APPLICATION_CODE_PUBLICATION_FIELDS
            ):
                raise ValueError(
                    "stable application update exceeds code publication"
                )
            code_publications.append(
                f"`{address}` (modified fields: "
                + ", ".join(f"`{field}`" for field in sorted(fields))
                + ")"
            )
        scope_lines = [
            "- Stable aliases unchanged: " + ", ".join(unchanged_aliases) + ".",
            *(
                [
                    "- Application code publication only: "
                    + "; ".join(code_publications)
                    + "."
                ]
                if code_publications
                else []
            ),
            *(
                [
                    "- Application functions unchanged: "
                    + ", ".join(unchanged_applications)
                    + "."
                ]
                if unchanged_applications
                else []
            ),
        ]

    return "\n".join(
        [
            f"- Binary SHA-256: `{record['plan_sha256']}`",
            f"- Expires: `{record['expires_at']}`",
            "- Terraform actions:",
            *(changes or ["- none"]),
            *scope_lines,
            (
                f"- Candidate: `{record['candidate_record_key']}`; VersionId "
                f"`{record['candidate_record_version']}`; SHA-256 "
                f"`{record['candidate_record_sha256']}`."
            ),
            (
                f"- Configuration SHA-256: `{record['configuration_sha256']}`; "
                f"provider-lock SHA-256: `{record['provider_lock_sha256']}`."
            ),
            (
                f"- State identity: lineage `{record['state_lineage']}`, serial "
                f"`{record['state_serial']}`, S3 VersionId "
                f"`{record['state_object_version']}`."
            ),
            (
                "- Object proofs: binary VersionId "
                f"`{object_proofs['binary'][0]}`; JSON VersionId "
                f"`{object_proofs['json'][0]}`, SHA-256 "
                f"`{object_proofs['json'][1]}`; record VersionId "
                f"`{object_proofs['record'][0]}`, SHA-256 "
                f"`{object_proofs['record'][1]}`. Record binds the exact binary and JSON."
            ),
        ]
    )


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--run-id", required=True)
    parser.add_argument("--repo-root", type=Path, required=True)
    parser.add_argument("--plan-name", required=True)
    parser.add_argument(
        "--phase", choices=("prepare", "activate"), default="prepare"
    )
    parser.add_argument("--commit", required=True)
    parser.add_argument("--candidate-key", required=True)
    parser.add_argument("--candidate-version", required=True)
    parser.add_argument("--candidate-sha256", required=True)
    args = parser.parse_args()
    if (
        not re.fullmatch(r"[0-9]+", args.run_id)
        or not review.PLAN_ID_RE.fullmatch(args.plan_name)
        or not review.COMMIT_RE.fullmatch(args.commit)
        or not review.SHA256_RE.fullmatch(args.candidate_sha256)
        or not re.fullmatch(r"[A-Za-z0-9._-]{1,128}", args.candidate_version)
        or not re.fullmatch(
            r"releases/dev/candidates/[0-9a-f]{40}/[0-9]+/[0-9a-f]{64}\.json",
            args.candidate_key,
        )
        or not args.candidate_key.endswith(f"/{args.candidate_sha256}.json")
        or (
            args.phase == "prepare"
            and not args.candidate_key.startswith(
                f"releases/dev/candidates/{args.commit}/"
            )
        )
    ):
        parser.error("an exact valid plan and candidate identity is required")

    plan_id = f"{args.plan_name}-{args.run_id}"
    prefix = f"plans/{args.plan_name}/{args.run_id}/{args.phase}"
    plan_key = f"{prefix}/terraform.tfplan"
    json_key = f"{prefix}/terraform-plan.json"
    record_key = f"{prefix}/plan-record.json"
    stage = "read saved objects"
    try:
        with tempfile.TemporaryDirectory(prefix="private-plan-review-") as directory:
            private = Path(directory)
            plan_file = private / "terraform.tfplan"
            json_file = private / "terraform-plan.json"
            record_file = private / "plan-record.json"
            stage = "read binary"
            plan_version, plan_sha = read_exact_object(plan_key, plan_file)
            stage = "read JSON"
            json_version, json_sha = read_exact_object(json_key, json_file)
            stage = "read record"
            record_version, record_sha = read_exact_object(record_key, record_file)
            record = json.loads(record_file.read_text())
            plan = json.loads(json_file.read_text())

            stage = "verify artifact linkage"
            verify_artifact_links(
                record,
                plan_key,
                plan_version,
                plan_sha,
                json_key,
                json_version,
                json_sha,
                args,
            )
            stage = "verify configuration"
            config_sha = review.configuration_sha256(args.repo_root.resolve())
            lock_sha = sha256(args.repo_root / "gootip-infra/.terraform.lock.hcl")
            if (
                record.get("configuration_sha256") != config_sha
                or record.get("provider_lock_sha256") != lock_sha
            ):
                raise ValueError("saved plan configuration does not match current main")

            stage = "verify expiry"
            created = review.parse_time(record["created_at"])
            expires = review.parse_time(record["expires_at"])
            if expires - created > review.MAX_PLAN_AGE or expires <= datetime.now(UTC):
                raise ValueError(
                    "saved plan is expired or has an invalid validity window"
                )

            stage = "verify binary-to-JSON correspondence"
            shown = subprocess.run(
                ["terraform", "show", "-json", str(plan_file)],
                cwd=args.repo_root.resolve() / "gootip-infra",
                check=True,
                capture_output=True,
                text=True,
            )
            if json.loads(shown.stdout) != plan:
                raise ValueError("saved JSON does not correspond to the saved binary")
            if plan.get("terraform_version") != record.get("terraform_version"):
                raise ValueError("plan Terraform version does not match its record")

            stage = "verify plan review record"
            review.verify_plan(
                argparse.Namespace(
                    plan_file=plan_file,
                    record=record_file,
                    expected_plan_id=plan_id,
                    expected_phase=args.phase,
                    expected_commit_sha=args.commit,
                    expected_account_id="254234664925",
                    expected_region="us-east-2",
                    expected_terraform_version=record["terraform_version"],
                    expected_provider_lock_sha256=lock_sha,
                    expected_configuration_sha256=config_sha,
                    expected_plan_sha256=plan_sha,
                    expected_candidate_record_key=args.candidate_key,
                    expected_candidate_record_version=args.candidate_version,
                    expected_candidate_record_sha256=args.candidate_sha256,
                    expected_plan_object_key=plan_key,
                    expected_plan_object_version=plan_version,
                    now=datetime.now(UTC).isoformat(),
                    for_apply=False,
                    approval_reference=None,
                    risk_approved_plan_sha256=None,
                )
            )
            if "db_config_artifact" in record:
                stage = "verify DB-config workspace artifact"
                artifact = review.verify_db_config_artifact(record, plan)
                db_version, db_sha = read_exact_object(
                    artifact["key"], private / "db-config-lambda.zip"
                )
                if (db_version, db_sha) != (artifact["version_id"], artifact["sha256"]):
                    raise ValueError("DB-config workspace artifact identity mismatch")
                print(
                    f"- DB-config workspace artifact: `{artifact['key']}`; "
                    f"VersionId `{db_version}`; SHA-256 `{db_sha}`; matches the saved plan."
                )
            stage = "verify stable resources and produce sanitized summary"
            print(
                safe_summary(
                    plan,
                    record,
                    {
                        "binary": (plan_version, plan_sha),
                        "json": (json_version, json_sha),
                        "record": (record_version, record_sha),
                    },
                    phase=args.phase,
                )
            )
    except subprocess.CalledProcessError as error:
        aws_error = re.search(
            r"An error occurred \(([A-Za-z0-9]+)\) when calling",
            error.stderr or "",
        )
        code = aws_error.group(1) if aws_error else "unavailable"
        print(
            f"Private plan review failed during {stage}; "
            f"sanitized AWS error code: {code}; object contents were withheld.",
            file=sys.stderr,
        )
        return 1
    except (
        OSError,
        ValueError,
        KeyError,
        json.JSONDecodeError,
    ):
        print(
            f"Private plan review failed during {stage}; object contents were withheld.",
            file=sys.stderr,
        )
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
