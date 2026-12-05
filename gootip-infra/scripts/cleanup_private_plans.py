"""Expire old versioned Terraform plan objects and no other S3 keys."""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Protocol

BUCKET = "gootip-deployment-artifacts-254234664925"
MAX_AGE_HOURS = 24
PROBE_KEY_RE = re.compile(
    r"^plans/diagnostic-uploader-probe/[0-9]+/prepare/"
    r"terraform-plan-diagnostic\.log$"
)
VERSION_ID_RE = re.compile(r"^[A-Za-z0-9._-]{1,128}$")
CONSUMED_PREFIX_RE = re.compile(
    r"^plans/[A-Za-z0-9][A-Za-z0-9._-]{0,89}/[1-9][0-9]*/(?:prepare|activate)/$"
)


class VersionStore(Protocol):
    def list_versions(
        self, prefix: str, key_marker: str | None, version_marker: str | None
    ) -> dict: ...

    def delete_version(self, key: str, version_id: str) -> None: ...


class AwsCliVersionStore:
    def _run(self, args: list[str]) -> dict:
        result = subprocess.run(
            ["aws", "s3api", *args, "--region", "us-east-2", "--output", "json"],
            capture_output=True,
            text=True,
            check=False,
        )
        if result.returncode:
            error = re.search(r"An error occurred \(([A-Za-z0-9_.-]+)\)", result.stderr)
            code = error.group(1) if error else f"exit-{result.returncode}"
            raise RuntimeError(f"S3 {args[0]} failed: {code}")
        return json.loads(result.stdout)

    def list_versions(self, prefix, key_marker, version_marker):
        args = [
            "list-object-versions",
            "--no-paginate",
            "--bucket",
            BUCKET,
            "--prefix",
            prefix,
            "--expected-bucket-owner",
            "254234664925",
        ]
        if key_marker:
            args.extend(["--key-marker", key_marker])
        if version_marker:
            args.extend(["--version-id-marker", version_marker])
        return self._run(args)

    def delete_version(self, key, version_id):
        self._run(
            [
                "delete-object",
                "--bucket",
                BUCKET,
                "--key",
                key,
                "--version-id",
                version_id,
                "--expected-bucket-owner",
                "254234664925",
            ]
        )


def parse_time(value: str) -> datetime:
    parsed = datetime.fromisoformat(value)
    if parsed.tzinfo is None:
        raise ValueError("S3 LastModified must include a timezone")
    return parsed.astimezone(UTC)


def list_plan_versions(store: VersionStore, prefix: str = "plans/") -> list[dict]:
    key_marker = version_marker = None
    entries = []
    while True:
        page = store.list_versions(prefix, key_marker, version_marker)
        entries.extend([*page.get("Versions", []), *page.get("DeleteMarkers", [])])
        if not page.get("IsTruncated"):
            return entries
        next_key = page.get("NextKeyMarker")
        next_version = page.get("NextVersionIdMarker")
        if not next_key or (next_key, next_version) == (key_marker, version_marker):
            raise RuntimeError(
                "S3 version listing returned no advancing continuation key"
            )
        key_marker, version_marker = next_key, next_version


def validate_consumed_prefixes(prefixes: list[str]) -> None:
    if (
        not isinstance(prefixes, list)
        or len(prefixes) > 20
        or any(
            not isinstance(p, str) or not CONSUMED_PREFIX_RE.fullmatch(p)
            for p in prefixes
        )
    ):
        raise ValueError(
            "consumed prefixes must identify exact plans/<id>/<run>/<phase>/ directories"
        )


def cleanup_plan_versions(
    store: VersionStore,
    *,
    now: datetime,
    max_age: timedelta = timedelta(hours=MAX_AGE_HOURS),
    consumed_prefixes: list[str] | None = None,
) -> dict:
    if now.tzinfo is None or max_age <= timedelta(0):
        raise ValueError("cleanup requires an aware clock and a positive retention")
    cutoff = now.astimezone(UTC) - max_age
    prefixes = [] if consumed_prefixes is None else consumed_prefixes
    validate_consumed_prefixes(prefixes)

    def eligible(entries):
        return [
            e
            for e in entries
            if (
                e.get("Key", "").startswith("plans/")
                and re.fullmatch(r"[A-Za-z0-9._/-]+", e["Key"])
                and not any(part in {"", ".", ".."} for part in e["Key"].split("/"))
                and e.get("VersionId")
            )
        ]

    # Finish pagination before deleting versions used as continuation markers.
    before = eligible(list_plan_versions(store))
    expired = [e for e in before if parse_time(e["LastModified"]) <= cutoff]
    consumed = [e for e in before if any(e["Key"].startswith(p) for p in prefixes)]
    targets = {(e["Key"], e["VersionId"]) for e in [*expired, *consumed]}
    for key, version_id in sorted(targets):
        store.delete_version(key, version_id)
    after = eligible(list_plan_versions(store))
    overdue = sum(parse_time(e["LastModified"]) <= cutoff for e in after)
    consumed_remaining = sum(
        any(e["Key"].startswith(p) for p in prefixes) for e in after
    )
    if (
        overdue
        or consumed_remaining
        or targets.intersection((e["Key"], e["VersionId"]) for e in after)
    ):
        raise RuntimeError("private-plan removal verification failed; versions remain")
    return {
        "examined_versions": len(before),
        "overdue_versions_before": len(expired),
        "deleted_versions": len(targets),
        "consumed_versions_deleted": len(consumed),
        "overdue_versions_after": overdue,
        "consumed_versions_remaining": consumed_remaining,
        "oldest_remaining_age_hours": round(
            max(
                (
                    (now - parse_time(e["LastModified"])).total_seconds() / 3600
                    for e in after
                ),
                default=0,
            ),
            3,
        ),
    }


def cleanup_exact_probe_version(
    store: VersionStore, *, key: str, version_id: str
) -> None:
    if not PROBE_KEY_RE.fullmatch(key) or not VERSION_ID_RE.fullmatch(version_id):
        raise ValueError(
            "exact cleanup is limited to a versioned uploader probe object"
        )
    store.delete_version(key, version_id)
    remaining = list_plan_versions(store, key)
    if any(
        entry.get("Key") == key and entry.get("VersionId") == version_id
        for entry in remaining
    ):
        raise RuntimeError("exact probe object version remains after cleanup")


def verify_cleanup_identity() -> None:
    result = subprocess.run(
        ["aws", "sts", "get-caller-identity", "--output", "json"],
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode:
        raise RuntimeError("cleanup role identity could not be verified")
    identity = json.loads(result.stdout)
    if identity.get("Account") != "254234664925" or not str(
        identity.get("Arn", "")
    ).startswith("arn:aws:sts::254234664925:assumed-role/gootip-ci-cleanup/"):
        raise RuntimeError("private plan cleanup requires the dedicated cleanup role")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--max-age-hours", type=int, default=MAX_AGE_HOURS)
    parser.add_argument("--exact-key")
    parser.add_argument("--exact-version-id")
    parser.add_argument("--consumed-prefixes", default="[]")
    parser.add_argument("--report", type=Path)
    args = parser.parse_args()
    report = {
        "schema_version": 1,
        "record_type": "private_plan_cleanup",
        "workflow_run_id": os.environ.get("GITHUB_RUN_ID"),
        "checked_at_utc": datetime.now(UTC).isoformat(),
        "retention_hours": MAX_AGE_HOURS,
        "status": "failed",
    }
    exit_code = 0
    try:
        if bool(args.exact_key) != bool(args.exact_version_id):
            raise ValueError("exact cleanup requires both key and version ID")
        if args.max_age_hours != MAX_AGE_HOURS:
            raise ValueError("private plans use the fixed 24-hour retention window")
        prefixes = json.loads(args.consumed_prefixes)
        validate_consumed_prefixes(prefixes)
        if args.exact_key and prefixes:
            raise ValueError(
                "probe cleanup cannot be combined with consumed plan cleanup"
            )
        verify_cleanup_identity()
        store = AwsCliVersionStore()
        if args.exact_key:
            cleanup_exact_probe_version(
                store, key=args.exact_key, version_id=args.exact_version_id
            )
            print("Removed and verified one exact uploader-probe object version.")
            report.update(mode="exact_probe", deleted_versions=1)
        else:
            report.update(
                mode="expired_and_consumed",
                **cleanup_plan_versions(
                    store,
                    now=datetime.now(UTC),
                    consumed_prefixes=prefixes,
                ),
            )
            print(
                f"Removed and verified {report['deleted_versions']} private-plan object versions."
            )
            if report["overdue_versions_before"]:
                print(
                    f"::warning::Found {report['overdue_versions_before']} overdue private-plan versions; removed and verified."
                )
        report["status"] = "succeeded"
    except (OSError, ValueError, RuntimeError, json.JSONDecodeError) as error:
        print(f"private plan cleanup failed: {error}", file=sys.stderr)
        exit_code = 1
    if args.report:
        args.report.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n")
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with Path(os.environ["GITHUB_STEP_SUMMARY"]).open("a") as summary:
            summary.write(
                "\n### Private plan cleanup\n\n```json\n"
                + json.dumps(report, indent=2, sort_keys=True)
                + "\n```\n"
            )
    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())
