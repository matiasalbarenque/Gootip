"""Run one read-only Auth and Core migration validation each."""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

from migration_protocol import MigrationError, invoke

COMMIT_RE = re.compile(r"^[0-9a-f]{40}$")
DIGEST_RE = re.compile(r"^[0-9a-f]{64}$")
VERSION_RE = re.compile(r"^[1-9][0-9]*$")


def validate_candidate(candidate: dict, versions: dict[str, dict[str, str]], run_id: str) -> dict:
    commit = candidate.get("commit_sha")
    if not isinstance(commit, str) or not COMMIT_RE.fullmatch(commit):
        raise MigrationError("candidate commit identity is invalid")
    if not re.fullmatch(r"[A-Za-z0-9._-]{1,90}", run_id):
        raise MigrationError("validation correlation ID is invalid")

    results = {}
    for service in ("auth", "core"):
        details = candidate["services"][service]["artifacts"]["migration"]
        manifest = details.get("migration_manifest_sha256")
        version = versions.get(service, {}).get("runner_version")
        if not isinstance(manifest, str) or not DIGEST_RE.fullmatch(manifest):
            raise MigrationError(f"{service}: candidate migration manifest identity is invalid")
        if not isinstance(version, str) or not VERSION_RE.fullmatch(version):
            raise MigrationError(f"{service}: exact deployment runner version is invalid")

        try:
            response = invoke(
                service,
                "validate",
                commit_sha=commit,
                manifest_sha256=manifest,
                runner_version=version,
                run_id_prefix=run_id,
            )
        except MigrationError as error:
            raise MigrationError(f"{service}: {error}") from error
        pending = response["pending_ids" if service == "auth" else "pending_names"]
        results[service] = {
            "evidence_type": "validate_only",
            "operation": response["operation"],
            "commit_sha": response["commit_sha"],
            "runner_version": version,
            "manifest_sha256": manifest,
            "status": response["status"],
            "history_sha256": response["history_sha256"],
            "pending": pending,
            "run_id": response["run_id"],
        }
        print(
            f"{service}: version={version}; manifest_match=yes "
            f"({manifest}); status={response['status']}; "
            f"history_sha256={response['history_sha256']}; "
            f"pending={json.dumps(pending, separators=(',', ':'))}",
            flush=True,
        )
    return results


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--candidate", type=Path, required=True)
    parser.add_argument("--versions", type=Path, required=True)
    parser.add_argument("--run-id", required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    try:
        candidate = json.loads(args.candidate.read_text())
        versions = json.loads(args.versions.read_text())
        results = validate_candidate(candidate, versions, args.run_id)
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(results, indent=2, sort_keys=True) + "\n")
    except (OSError, KeyError, TypeError, json.JSONDecodeError, MigrationError) as error:
        print(f"Read-only migration validation failed; stopped without retry or SQL apply: {error}", file=sys.stderr)
        return 1
    print("Auth and Core read-only migration validation completed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
