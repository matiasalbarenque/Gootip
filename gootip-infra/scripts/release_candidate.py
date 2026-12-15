"""Fetch and verify one exact, versioned candidate release from S3."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
import tempfile
from pathlib import Path
from typing import Protocol

import publish_release_artifacts as publisher
import verify_release_artifacts as verifier

ACCOUNT_ID = "254234664925"
BUCKET = f"gootip-deployment-artifacts-{ACCOUNT_ID}"
SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
COMMIT_RE = re.compile(r"^[0-9a-f]{40}$")
RUN_ID_RE = re.compile(r"^[0-9]+$")


class ObjectStore(Protocol):
    def get_object(
        self, bucket: str, key: str, path: Path, version_id: str | None = None
    ) -> dict | None: ...


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _versioned_object(
    store: ObjectStore,
    key: str,
    version_id: str,
    digest: str,
    destination: Path,
) -> None:
    if not version_id or version_id == "null" or not SHA256_RE.fullmatch(digest):
        raise ValueError(f"invalid immutable object identity: {key}")
    response = store.get_object(BUCKET, key, destination, version_id)
    if not response or response.get("VersionId") != version_id:
        raise ValueError(f"object VersionId mismatch: {key}")
    if sha256_file(destination) != digest:
        raise ValueError(f"object SHA-256 mismatch: {key}")


def fetch_candidate(
    store: ObjectStore,
    *,
    candidate_key: str,
    candidate_version_id: str,
    candidate_sha256: str,
    expected_commit: str,
    artifact_root: Path,
) -> dict:
    """Download exact S3 versions and validate every candidate byte locally."""
    if (
        not COMMIT_RE.fullmatch(expected_commit)
        or not SHA256_RE.fullmatch(candidate_sha256)
        or not candidate_version_id
        or candidate_version_id == "null"
        or not candidate_key.startswith(f"releases/dev/candidates/{expected_commit}/")
        or not candidate_key.endswith(f"/{candidate_sha256}.json")
    ):
        raise ValueError("invalid candidate identity")

    with tempfile.TemporaryDirectory(prefix="gootip-candidate-") as temp:
        record_path = Path(temp) / "candidate.json"
        _versioned_object(
            store,
            candidate_key,
            candidate_version_id,
            candidate_sha256,
            record_path,
        )
        try:
            candidate = json.loads(record_path.read_text())
        except (OSError, json.JSONDecodeError) as error:
            raise ValueError("candidate record is not valid JSON") from error

    run_id = candidate.get("workflow_run_id") if isinstance(candidate, dict) else None
    baseline, baseline_sha256 = publisher.read_adopted_baseline()
    expected_key = (
        f"releases/dev/candidates/{expected_commit}/{run_id}/{candidate_sha256}.json"
    )
    if (
        candidate_key != expected_key
        or not isinstance(run_id, str)
        or not RUN_ID_RE.fullmatch(run_id)
        or candidate.get("commit_sha") != expected_commit
        or candidate.get("record_type") != "candidate_release"
        or candidate.get("schema_version") != 1
        or candidate.get("environment") != "dev"
        or candidate.get("aws_account_id") != ACCOUNT_ID
        or candidate.get("region") != "us-east-2"
        or candidate.get("adopted_baseline_sha256") != baseline_sha256
        or candidate.get("api_origin") != baseline.get("api_origin")
    ):
        raise ValueError("candidate identity does not match the requested release")

    for service, config in verifier.SERVICES.items():
        details = candidate.get("services", {}).get(service)
        if not isinstance(details, dict) or not isinstance(
            details.get("artifacts"), dict
        ):
            raise ValueError(f"candidate is missing service artifacts: {service}")
        if set(details["artifacts"]) != set(config["artifacts"]):
            raise ValueError(f"candidate artifact set is invalid: {service}")
        for name, (filename, _, _) in config["artifacts"].items():
            artifact = details["artifacts"][name]
            digest = artifact.get("sha256")
            key = artifact.get("s3_key", "")
            if artifact.get(
                "filename"
            ) != filename or not verifier.content_addressed_s3_key_matches(
                key, service, digest, filename
            ):
                raise ValueError(f"candidate artifact key is invalid: {service}/{name}")
            destination = artifact_root / config["directory"] / filename
            destination.parent.mkdir(parents=True, exist_ok=True)
            _versioned_object(
                store,
                key,
                artifact.get("s3_version_id", ""),
                digest,
                destination,
            )

    layer = candidate.get("layer")
    if not isinstance(layer, dict):
        raise ValueError("candidate is missing its RDS CA layer")
    layer_key = layer.get("s3_key", "")
    if (
        layer.get("filename") != "gootip-infra/rds-ca-layer.zip"
        or not verifier.content_addressed_s3_key_matches(
            layer_key, "rds-ca-layer", layer.get("sha256"), "rds-ca-layer.zip"
        )
    ):
        raise ValueError("candidate RDS CA layer key is invalid")
    layer_path = artifact_root / layer["filename"]
    layer_path.parent.mkdir(parents=True, exist_ok=True)
    _versioned_object(
        store,
        layer_key,
        layer.get("s3_version_id", ""),
        layer.get("sha256", ""),
        layer_path,
    )
    layer_path.with_name(layer_path.name + ".sha256").write_text(
        f"{layer['sha256']}  {layer_path.name}\n"
    )

    candidate_file = artifact_root / "candidate_release.json"
    candidate_file.write_text(json.dumps(candidate, indent=2, sort_keys=True) + "\n")
    return publisher.validate_candidate(
        candidate_file,
        artifact_root,
        expected_commit,
        run_id,
    )


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--candidate-key", required=True)
    parser.add_argument("--candidate-version-id", required=True)
    parser.add_argument("--candidate-sha256", required=True)
    parser.add_argument("--commit", required=True)
    parser.add_argument("--artifact-root", type=Path, required=True)
    args = parser.parse_args()
    try:
        candidate = fetch_candidate(
            publisher.AwsCliS3(),
            candidate_key=args.candidate_key,
            candidate_version_id=args.candidate_version_id,
            candidate_sha256=args.candidate_sha256,
            expected_commit=args.commit,
            artifact_root=args.artifact_root,
        )
    except (OSError, ValueError, KeyError, TypeError, RuntimeError) as error:
        print(f"candidate download rejected: {error}", file=sys.stderr)
        return 1
    print(
        f"Verified candidate {candidate['commit_sha']} / run "
        f"{candidate['workflow_run_id']} and all exact artifact versions."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
