"""Fail closed unless both candidate migration runs have exact clean evidence."""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path


DIGEST_RE = re.compile(r"^[0-9a-f]{64}$")


def verify_results(
    candidate: dict, results: dict, runner_versions: dict[str, str]
) -> None:
    if set(results) != {"auth", "core"} or set(runner_versions) != {"auth", "core"}:
        raise ValueError("migration evidence must contain exactly Auth and Core")
    for service in ("auth", "core"):
        expected_manifest = candidate["services"][service]["artifacts"]["migration"][
            "migration_manifest_sha256"
        ]
        item = results[service]
        if item.get("evidence_type") == "validate_only":
            if (
                item.get("operation") != "validate"
                or item.get("commit_sha") != candidate.get("commit_sha")
                or item.get("status") != "succeeded"
                or item.get("runner_version") != runner_versions[service]
                or item.get("manifest_sha256") != expected_manifest
                or not DIGEST_RE.fullmatch(str(item.get("history_sha256", "")))
                or item.get("pending") != []
                or not isinstance(item.get("run_id"), str)
                or not item["run_id"].endswith(f"-{service}-validate")
            ):
                raise ValueError(
                    f"{service} read-only validation evidence is incomplete or mismatched"
                )
            continue
        if (
            item.get("status") != "verified"
            or item.get("runner_version") != runner_versions[service]
            or item.get("manifest_sha256") != expected_manifest
            or not DIGEST_RE.fullmatch(str(item.get("history_sha256", "")))
            or item.get("pending") != []
            or not isinstance(item.get("operations"), list)
            or len(item["operations"]) != 4
        ):
            raise ValueError(f"{service} migration evidence is incomplete or mismatched")
        expected_operations = ["validate", "apply", "validate", "apply"]
        for operation, expected_name in zip(item["operations"], expected_operations):
            if (
                operation.get("operation") != expected_name
                or operation.get("commit_sha") != candidate.get("commit_sha")
                or operation.get("manifest_sha256") != expected_manifest
                or operation.get("error_code") is not None
                or operation.get("status")
                not in ({"succeeded"} if expected_name == "validate" else {"succeeded", "no_changes"})
            ):
                raise ValueError(f"{service} migration operation evidence is invalid")
        if (
            item["operations"][-1].get("history_sha256") != item["history_sha256"]
            or item["operations"][-1].get("pending_ids", item["operations"][-1].get("pending_names"))
        ):
            raise ValueError(f"{service} migration history is not fully applied")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--candidate", type=Path, required=True)
    parser.add_argument("--results", type=Path, required=True)
    parser.add_argument("--auth-runner-version", required=True)
    parser.add_argument("--core-runner-version", required=True)
    args = parser.parse_args()
    try:
        verify_results(
            json.loads(args.candidate.read_text()),
            json.loads(args.results.read_text()),
            {
                "auth": args.auth_runner_version,
                "core": args.core_runner_version,
            },
        )
    except (OSError, KeyError, TypeError, json.JSONDecodeError, ValueError) as error:
        print(f"migration evidence rejected; activation is blocked: {error}", file=sys.stderr)
        return 1
    print("Auth and Core migration evidence matches the exact candidate.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
