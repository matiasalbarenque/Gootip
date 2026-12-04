"""Expire old versioned Terraform plan objects and no other S3 keys."""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from typing import Protocol

BUCKET = "gootip-deployment-artifacts-254234664925"
MAX_AGE_HOURS = 24
PROBE_KEY_RE = re.compile(
    r"^plans/diagnostic-uploader-probe/[0-9]+/prepare/"
    r"terraform-plan-diagnostic\.log$"
)
VERSION_ID_RE = re.compile(r"^[A-Za-z0-9._-]{1,128}$")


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
        )
        if result.returncode:
            raise RuntimeError("private-plan cleanup AWS request failed")
        return json.loads(result.stdout)

    def list_versions(self, prefix, key_marker, version_marker):
        args = [
            "list-object-versions",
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
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        raise ValueError("S3 LastModified must include a timezone")
    return parsed.astimezone(timezone.utc)


def cleanup_old_versions(
    store: VersionStore,
    *,
    now: datetime,
    max_age: timedelta = timedelta(hours=MAX_AGE_HOURS),
) -> int:
    if now.tzinfo is None or max_age <= timedelta(0):
        raise ValueError("cleanup requires an aware clock and a positive retention")
    cutoff = now.astimezone(timezone.utc) - max_age
    key_marker = version_marker = None
    removed = 0
    while True:
        page = store.list_versions("plans/", key_marker, version_marker)
        entries = [
            *page.get("Versions", []),
            *page.get("DeleteMarkers", []),
        ]
        for entry in entries:
            key = entry.get("Key", "")
            version_id = entry.get("VersionId", "")
            if (
                not key.startswith("plans/")
                or key.startswith("plans/../")
                or not version_id
                or not re.fullmatch(r"[A-Za-z0-9._/-]+", key)
            ):
                continue
            if parse_time(entry["LastModified"]) <= cutoff:
                store.delete_version(key, version_id)
                removed += 1
        if not page.get("IsTruncated"):
            break
        key_marker = page.get("NextKeyMarker")
        version_marker = page.get("NextVersionIdMarker")
        if not key_marker:
            raise RuntimeError("S3 version listing returned no continuation key")
    return removed


def cleanup_exact_probe_version(
    store: VersionStore, *, key: str, version_id: str
) -> None:
    if not PROBE_KEY_RE.fullmatch(key) or not VERSION_ID_RE.fullmatch(version_id):
        raise ValueError("exact cleanup is limited to a versioned uploader probe object")
    store.delete_version(key, version_id)
    page = store.list_versions(key, None, None)
    remaining = [
        *page.get("Versions", []),
        *page.get("DeleteMarkers", []),
    ]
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
    )
    if result.returncode:
        raise RuntimeError("cleanup role identity could not be verified")
    identity = json.loads(result.stdout)
    if (
        identity.get("Account") != "254234664925"
        or not str(identity.get("Arn", "")).startswith(
            "arn:aws:sts::254234664925:assumed-role/gootip-ci-cleanup/"
        )
    ):
        raise RuntimeError("private plan cleanup requires the dedicated cleanup role")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--max-age-hours", type=int, default=MAX_AGE_HOURS)
    parser.add_argument("--exact-key")
    parser.add_argument("--exact-version-id")
    args = parser.parse_args()
    try:
        if bool(args.exact_key) != bool(args.exact_version_id):
            raise ValueError("exact cleanup requires both key and version ID")
        if args.max_age_hours != MAX_AGE_HOURS:
            raise ValueError("private plans use the fixed 24-hour retention window")
        verify_cleanup_identity()
        store = AwsCliVersionStore()
        if args.exact_key:
            cleanup_exact_probe_version(
                store, key=args.exact_key, version_id=args.exact_version_id
            )
            print("Removed and verified one exact uploader-probe object version.")
            return 0
        removed = cleanup_old_versions(store, now=datetime.now(timezone.utc))
    except (OSError, ValueError, RuntimeError, json.JSONDecodeError) as error:
        print(f"private plan cleanup failed: {error}", file=sys.stderr)
        return 1
    print(f"Removed {removed} expired private-plan object versions.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
