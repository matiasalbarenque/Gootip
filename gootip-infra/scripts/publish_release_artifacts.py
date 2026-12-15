"""Publish a verified dev candidate and retain its exact S3 object versions."""

from __future__ import annotations

import argparse
import base64
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Protocol

import verify_release_artifacts as verifier

ACTIVE_RELEASE_KEY = "releases/dev/active.json"
REGION = "us-east-2"
ADOPTED_BASELINE_PATH = (
    Path(__file__).resolve().parents[1] / "releases/dev/adopted-baseline.json"
)
SHA256_PATTERN = re.compile(r"[0-9a-f]{64}")
COMMIT_PATTERN = re.compile(r"[0-9a-f]{40}")
RUN_ID_PATTERN = re.compile(r"[0-9]+")


class S3Client(Protocol):
    def list_keys(self, bucket: str, prefix: str) -> list[str]: ...

    def get_object(
        self, bucket: str, key: str, path: Path, version_id: str | None = None
    ) -> dict | None: ...

    def put_object(self, bucket: str, key: str, path: Path, content_type: str) -> dict: ...


class AwsCliS3:
    def _run(self, arguments: list[str]) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            ["aws", "s3api", *arguments, "--region", REGION],
            capture_output=True,
            text=True,
        )

    def list_keys(self, bucket: str, prefix: str) -> list[str]:
        result = self._run(
            [
                "list-objects-v2",
                "--bucket",
                bucket,
                "--prefix",
                prefix,
                "--max-keys",
                "1",
            ]
        )
        if result.returncode:
            raise RuntimeError(f"ListObjects failed for {prefix}: {result.stderr.strip()}")
        response = json.loads(result.stdout)
        return [item["Key"] for item in response.get("Contents", [])]

    def get_object(
        self, bucket: str, key: str, path: Path, version_id: str | None = None
    ) -> dict | None:
        command = ["get-object", "--bucket", bucket, "--key", key]
        if version_id:
            command.extend(["--version-id", version_id])
        command.append(str(path))
        result = self._run(command)
        if result.returncode:
            error = re.search(r"\(([^)]+)\)", result.stderr)
            if error and error.group(1) == "NoSuchKey":
                return None
            raise RuntimeError(f"GetObject failed for {key}: {result.stderr.strip()}")
        return json.loads(result.stdout)

    def put_object(
        self, bucket: str, key: str, path: Path, content_type: str
    ) -> dict:
        result = self._run(
            [
                "put-object",
                "--bucket",
                bucket,
                "--key",
                key,
                "--body",
                str(path),
                "--content-type",
                content_type,
            ]
        )
        if result.returncode:
            raise RuntimeError(f"PutObject failed for {key}: {result.stderr.strip()}")
        return json.loads(result.stdout)


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def validate_candidate(
    candidate_path: Path,
    artifact_root: Path,
    expected_commit: str,
    expected_run_id: str,
) -> dict:
    try:
        candidate = json.loads(candidate_path.read_text())
    except (OSError, json.JSONDecodeError) as error:
        raise ValueError(f"cannot read candidate record: {error}") from error
    services = candidate.get("services") if isinstance(candidate, dict) else None
    if (
        not isinstance(candidate, dict)
        or candidate.get("schema_version") != 1
        or candidate.get("record_type") != "candidate_release"
        or candidate.get("commit_sha") != expected_commit
        or not COMMIT_PATTERN.fullmatch(expected_commit)
        or candidate.get("workflow_run_id") != expected_run_id
        or not RUN_ID_PATTERN.fullmatch(expected_run_id)
        or candidate.get("environment") != "dev"
        or candidate.get("region") != REGION
        or not isinstance(services, dict)
        or set(services) != set(verifier.SERVICES)
    ):
        raise ValueError("candidate identity or release schema does not match this run")

    for service, config in verifier.SERVICES.items():
        details = services[service]
        if not isinstance(details, dict) or not isinstance(details.get("artifacts"), dict):
            raise ValueError(f"candidate has invalid service metadata: {service}")
        if set(details.get("artifacts", {})) != set(config["artifacts"]):
            raise ValueError(f"candidate has unexpected artifacts for {service}")
        for artifact_name, (filename, expected_entries, _) in config["artifacts"].items():
            artifact = details["artifacts"][artifact_name]
            if not isinstance(artifact, dict):
                raise ValueError(f"candidate has invalid artifact metadata: {service}/{filename}")
            path = artifact_root / config["directory"] / filename
            if (
                artifact.get("filename") != filename
                or not SHA256_PATTERN.fullmatch(str(artifact.get("sha256", "")))
                or not verifier.content_addressed_s3_key_matches(
                    artifact.get("s3_key", ""),
                    service,
                    artifact.get("sha256", ""),
                    filename,
                )
                or not path.is_file()
                or sha256_file(path) != artifact["sha256"]
            ):
                raise ValueError(f"candidate artifact identity/hash mismatch: {service}/{filename}")
            entries, _ = verifier.inspect_archive(path, expected_entries)
            if sum(entries.values()) > verifier.MAX_UNCOMPRESSED_BYTES:
                raise ValueError(f"artifact exceeds Lambda size limit: {service}/{filename}")

    layer = candidate.get("layer")
    layer_path = artifact_root / "gootip-infra/rds-ca-layer.zip"
    if not isinstance(layer, dict):
        raise ValueError("candidate has invalid RDS CA layer metadata")
    if (
        layer.get("filename") != "gootip-infra/rds-ca-layer.zip"
        or not SHA256_PATTERN.fullmatch(str(layer.get("sha256", "")))
        or not verifier.content_addressed_s3_key_matches(
            layer.get("s3_key", ""),
            "rds-ca-layer",
            layer.get("sha256", ""),
            "rds-ca-layer.zip",
        )
        or not layer_path.is_file()
        or sha256_file(layer_path) != layer["sha256"]
    ):
        raise ValueError("candidate RDS CA layer identity/hash mismatch")
    entries, _ = verifier.inspect_archive(layer_path, None)
    if sum(entries.values()) > verifier.MAX_UNCOMPRESSED_BYTES:
        raise ValueError("RDS CA layer exceeds Lambda size limit")
    return candidate


def require_version_id(response: dict, key: str) -> str:
    version_id = response.get("VersionId")
    if not isinstance(version_id, str) or not version_id or version_id == "null":
        raise RuntimeError(f"S3 versioning did not return an immutable VersionId for {key}")
    return version_id


def verify_download(path: Path, expected_sha256: str, key: str) -> None:
    actual = sha256_file(path)
    if actual != expected_sha256:
        raise RuntimeError(f"S3 content hash mismatch for {key}: expected {expected_sha256}, got {actual}")


def publish_content_addressed_file(
    s3: S3Client,
    bucket: str,
    key: str,
    source: Path,
    expected_sha256: str,
    content_type: str,
) -> str:
    with tempfile.TemporaryDirectory(prefix="gootip-s3-verify-") as directory:
        downloaded = Path(directory) / "object"
        listed = key in s3.list_keys(bucket, key)
        existing = s3.get_object(bucket, key, downloaded) if listed else None
        if listed and existing is None:
            raise RuntimeError(f"S3 object disappeared after it was listed: {key}")
        if existing is not None:
            version_id = require_version_id(existing, key)
            verify_download(downloaded, expected_sha256, key)
            return version_id

        created = s3.put_object(bucket, key, source, content_type)
        version_id = require_version_id(created, key)
        verified = s3.get_object(bucket, key, downloaded, version_id)
        if verified is None:
            raise RuntimeError(f"new S3 object disappeared before verification: {key}")
        if require_version_id(verified, key) != version_id:
            raise RuntimeError(f"S3 returned a different object version while verifying {key}")
        verify_download(downloaded, expected_sha256, key)
        return version_id


def verify_reused_version(
    s3: S3Client, bucket: str, key: str, version_id: str, expected_sha256: str
) -> None:
    with tempfile.TemporaryDirectory(prefix="gootip-s3-reuse-") as directory:
        downloaded = Path(directory) / "object"
        response = s3.get_object(bucket, key, downloaded, version_id)
        if response is None or require_version_id(response, key) != version_id:
            raise RuntimeError(f"active release object version is unavailable: {key}")
        verify_download(downloaded, expected_sha256, key)


def read_active_release(
    s3: S3Client, bucket: str, account_id: str
) -> tuple[dict | None, str | None, str | None]:
    active, digest, version_id, _ = read_active_release_record(s3, bucket, account_id)
    return active, digest, version_id


def read_active_release_record(
    s3: S3Client, bucket: str, account_id: str
) -> tuple[dict | None, str | None, str | None, str | None]:
    with tempfile.TemporaryDirectory(prefix="gootip-active-release-") as directory:
        path = Path(directory) / "active.json"
        if ACTIVE_RELEASE_KEY not in s3.list_keys(bucket, ACTIVE_RELEASE_KEY):
            return None, None, None, None
        response = s3.get_object(bucket, ACTIVE_RELEASE_KEY, path)
        if response is None:
            raise RuntimeError("active release disappeared after it was listed")
        version_id = require_version_id(response, ACTIVE_RELEASE_KEY)
        etag = response.get("ETag")
        if not isinstance(etag, str) or not etag:
            raise RuntimeError("active release response did not include its ETag")
        active = verifier.load_active_release(path)
        if active["aws_account_id"] != account_id:
            raise RuntimeError("active release belongs to a different AWS account")
        return active, sha256_file(path), version_id, etag


def read_adopted_baseline(path: Path = ADOPTED_BASELINE_PATH) -> tuple[dict, str]:
    try:
        raw = path.read_bytes()
        baseline = json.loads(raw)
    except (OSError, json.JSONDecodeError) as error:
        raise ValueError("cannot read the committed adopted-release baseline") from error
    services = baseline.get("services") if isinstance(baseline, dict) else None
    if (
        not isinstance(baseline, dict)
        or baseline.get("schema_version") != 1
        or baseline.get("record_type") != "adopted_baseline"
        or baseline.get("environment") != "dev"
        or baseline.get("aws_account_id") != "254234664925"
        or baseline.get("region") != REGION
        or not re.fullmatch(
            r"https://[A-Za-z0-9.-]+", str(baseline.get("api_origin", ""))
        )
        or not isinstance(services, dict)
        or set(services) != set(verifier.SERVICES)
    ):
        raise ValueError("adopted baseline identity or schema is invalid")
    for service, details in services.items():
        if (
            not isinstance(details, dict)
            or details.get("function_name") != f"gootip-{service}-dev"
            or not re.fullmatch(r"[1-9][0-9]*", str(details.get("stable_version", "")))
            or not SHA256_PATTERN.fullmatch(str(details.get("api_artifact_sha256", "")))
            or not isinstance(details.get("code_sha256_base64"), str)
        ):
            raise ValueError(f"adopted baseline service identity is invalid: {service}")
        try:
            code_digest = base64.b64decode(
                details["code_sha256_base64"], validate=True
            ).hex()
        except (ValueError, TypeError) as error:
            raise ValueError(f"adopted baseline code digest is invalid: {service}") from error
        if code_digest != details["api_artifact_sha256"]:
            raise ValueError(f"adopted baseline API hash mismatch: {service}")
    return baseline, hashlib.sha256(raw).hexdigest()


def caller_account_and_role(expected_account: str) -> None:
    result = subprocess.run(
        ["aws", "sts", "get-caller-identity", "--output", "json"],
        capture_output=True,
        text=True,
    )
    if result.returncode:
        raise RuntimeError(f"GetCallerIdentity failed: {result.stderr.strip()}")
    identity = json.loads(result.stdout)
    expected_prefix = f"arn:aws:sts::{expected_account}:assumed-role/gootip-ci-publishing/"
    if identity.get("Account") != expected_account or not str(identity.get("Arn", "")).startswith(expected_prefix):
        raise RuntimeError("AWS caller is not the expected Gootip dev publishing role")


def publish_candidate(
    candidate: dict,
    artifact_root: Path,
    s3: S3Client,
    bucket: str,
    account_id: str,
    repository: str,
) -> tuple[dict, str, str, str]:
    (
        active,
        active_sha256,
        active_version_id,
        active_etag,
    ) = read_active_release_record(
        s3, bucket, account_id
    )
    adopted_baseline, adopted_baseline_sha256 = read_adopted_baseline()
    layer_changed = active is None or active["layer"]["sha256"] != candidate["layer"]["sha256"]
    changed_services = (
        sorted(candidate["services"])
        if active is None
        else verifier.compare_services(candidate["services"], active, layer_changed)
    )
    candidate["aws_account_id"] = account_id
    candidate["api_origin"] = adopted_baseline["api_origin"]
    candidate["changed_services"] = changed_services
    candidate["previous_active_commit_sha"] = active["commit_sha"] if active else None
    candidate["previous_active_record_sha256"] = active_sha256
    candidate["previous_active_record_version_id"] = active_version_id
    candidate["previous_active_record_etag"] = active_etag
    candidate["adopted_baseline_sha256"] = adopted_baseline_sha256
    candidate["candidate_identity"] = {
        "repository": repository,
        "commit_sha": candidate["commit_sha"],
        "workflow_run_id": candidate["workflow_run_id"],
        "aws_account_id": account_id,
        "environment": "dev",
        "region": REGION,
    }

    for service, service_record in candidate["services"].items():
        previous = active["services"][service] if active else None
        unchanged = previous is not None and service not in changed_services
        baseline_api_unchanged = False
        if unchanged:
            service_record["function_version"] = previous["function_version"]
        elif previous is None:
            baseline_service = adopted_baseline["services"][service]
            api_sha256 = service_record["artifacts"]["api"]["sha256"]
            if api_sha256 == baseline_service["api_artifact_sha256"]:
                baseline_api_unchanged = True
                service_record["function_version"] = baseline_service["stable_version"]
        for artifact_name, artifact in service_record["artifacts"].items():
            if unchanged:
                old_artifact = previous["artifacts"][artifact_name]
                if artifact["sha256"] != old_artifact["sha256"]:
                    raise RuntimeError(
                        f"{service} inputs are unchanged but {artifact_name} bytes differ from active"
                    )
                verify_reused_version(
                    s3,
                    bucket,
                    old_artifact["s3_key"],
                    old_artifact["s3_version_id"],
                    old_artifact["sha256"],
                )
                artifact.update(
                    s3_key=old_artifact["s3_key"],
                    s3_version_id=old_artifact["s3_version_id"],
                )
            else:
                filename = artifact["filename"]
                source = artifact_root / verifier.SERVICES[service]["directory"] / filename
                artifact["s3_version_id"] = publish_content_addressed_file(
                    s3,
                    bucket,
                    artifact["s3_key"],
                    source,
                    artifact["sha256"],
                    "application/zip",
                )
        if not unchanged and not baseline_api_unchanged:
            service_record["function_version"] = None

    if active and not layer_changed:
        old_layer = active["layer"]
        if candidate["layer"]["sha256"] != old_layer["sha256"]:
            raise RuntimeError("RDS CA layer changed unexpectedly during reuse")
        verify_reused_version(
            s3,
            bucket,
            old_layer["s3_key"],
            old_layer["s3_version_id"],
            old_layer["sha256"],
        )
        candidate["layer"].update(
            s3_key=old_layer["s3_key"],
            s3_version_id=old_layer["s3_version_id"],
        )
    else:
        candidate["layer"]["s3_version_id"] = publish_content_addressed_file(
            s3,
            bucket,
            candidate["layer"]["s3_key"],
            artifact_root / candidate["layer"]["filename"],
            candidate["layer"]["sha256"],
            "application/zip",
        )

    payload = (json.dumps(candidate, indent=2, sort_keys=True) + "\n").encode()
    record_sha256 = hashlib.sha256(payload).hexdigest()
    record_key = (
        f"releases/dev/candidates/{candidate['commit_sha']}/"
        f"{candidate['workflow_run_id']}/{record_sha256}.json"
    )
    with tempfile.TemporaryDirectory(prefix="gootip-candidate-record-") as directory:
        record_path = Path(directory) / "candidate.json"
        record_path.write_bytes(payload)
        version_id = publish_content_addressed_file(
            s3,
            bucket,
            record_key,
            record_path,
            record_sha256,
            "application/json",
        )
    return candidate, record_key, record_sha256, version_id


def write_summary(
    candidate: dict, key: str, digest: str, version_id: str, summary_path: str | None
) -> None:
    lines = [
        "## Dev release candidate published",
        "",
        f"- Candidate: `{candidate['commit_sha']} / run {candidate['workflow_run_id']}`",
        f"- Changed services: `{', '.join(candidate['changed_services']) or 'none'}`",
        f"- Candidate record: `s3://gootip-deployment-artifacts-{candidate['aws_account_id']}/{key}`",
        f"- Record SHA-256: `{digest}`",
        f"- Record VersionId: `{version_id}`",
        "- `releases/dev/active.json` was not modified; no application was deployed.",
    ]
    text = "\n".join(lines) + "\n"
    print(text, end="")
    if summary_path:
        with Path(summary_path).open("a") as stream:
            stream.write(text)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=("validate", "publish"))
    parser.add_argument("--candidate", type=Path, required=True)
    parser.add_argument("--artifact-root", type=Path, required=True)
    parser.add_argument("--commit", required=True)
    parser.add_argument("--run-id", required=True)
    parser.add_argument("--account-id")
    parser.add_argument("--bucket")
    parser.add_argument("--repository", default=os.environ.get("GITHUB_REPOSITORY", ""))
    parser.add_argument("--summary", default=os.environ.get("GITHUB_STEP_SUMMARY"))
    args = parser.parse_args()
    try:
        candidate = validate_candidate(
            args.candidate, args.artifact_root, args.commit, args.run_id
        )
        if args.command == "validate":
            print(f"Validated candidate {args.commit} for workflow run {args.run_id}.")
            return 0
        if not args.account_id or not args.bucket or not args.repository:
            raise ValueError("publish requires account, bucket, and repository identity")
        caller_account_and_role(args.account_id)
        published, key, digest, version_id = publish_candidate(
            candidate,
            args.artifact_root,
            AwsCliS3(),
            args.bucket,
            args.account_id,
            args.repository,
        )
        write_summary(published, key, digest, version_id, args.summary)
    except (
        OSError,
        ValueError,
        KeyError,
        TypeError,
        RuntimeError,
        subprocess.SubprocessError,
    ) as error:
        print(f"release candidate publication failed: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
