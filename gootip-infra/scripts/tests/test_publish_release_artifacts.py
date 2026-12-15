from __future__ import annotations

import fnmatch
import hashlib
import json
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

SCRIPTS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SCRIPTS))

import publish_release_artifacts as publisher
import verify_release_artifacts as verifier


class FakeS3:
    def __init__(self):
        self.objects: dict[tuple[str, str], list[tuple[str, bytes]]] = {}
        self.puts = 0
        self.errors: dict[str, Exception] = {}
        self.list_errors: dict[str, Exception] = {}

    def list_keys(self, bucket, prefix):
        if prefix in self.list_errors:
            raise self.list_errors[prefix]
        return [
            key
            for (object_bucket, key), versions in self.objects.items()
            if object_bucket == bucket and versions and key.startswith(prefix)
        ]

    def get_object(self, bucket, key, path, version_id=None):
        if key in self.errors:
            raise self.errors[key]
        versions = self.objects.get((bucket, key), [])
        if not versions:
            return None
        version = next(
            (item for item in versions if item[0] == version_id), None
        ) if version_id else versions[-1]
        if version is None:
            return None
        path.write_bytes(version[1])
        return {"VersionId": version[0], "ETag": '"fake-etag"'}

    def put_object(self, bucket, key, path, content_type):
        self.puts += 1
        version_id = f"version-{self.puts}"
        self.objects.setdefault((bucket, key), []).append(
            (version_id, path.read_bytes())
        )
        return {"VersionId": version_id}

    def add_object(self, bucket, key, version_id, body):
        self.objects[(bucket, key)] = [(version_id, body)]


def make_candidate(root: Path, commit: str, run_id: str) -> dict:
    services = {}
    for service, config in verifier.SERVICES.items():
        artifacts = {}
        directory = root / config["directory"]
        directory.mkdir(parents=True, exist_ok=True)
        for name, (filename, expected, _) in config["artifacts"].items():
            path = directory / filename
            path.parent.mkdir(parents=True, exist_ok=True)
            entries = expected or {"migrations/manifest.json"}
            with zipfile.ZipFile(path, "w") as archive:
                for item in entries:
                    archive.writestr(item, b"{}" if item.endswith(".json") else b"test")
            digest = publisher.sha256_file(path)
            artifacts[name] = {
                "filename": filename,
                "sha256": digest,
                "s3_key": f"releases/dev/{commit}/{service}/{digest}/{filename}",
                "s3_version_id": None,
            }
        services[service] = {
            "input_fingerprint_sha256": hashlib.sha256(service.encode()).hexdigest(),
            "function_version": None,
            "artifacts": artifacts,
        }

    layer_path = root / "gootip-infra/rds-ca-layer.zip"
    layer_path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(layer_path, "w") as archive:
        archive.writestr("ca.pem", b"test-ca")
    layer_sha = publisher.sha256_file(layer_path)
    return {
        "schema_version": 1,
        "record_type": "candidate_release",
        "commit_sha": commit,
        "workflow_run_id": run_id,
        "workflow_run_url": f"https://github.com/example/Gootip/actions/runs/{run_id}",
        "environment": "dev",
        "aws_account_id": None,
        "region": "us-east-2",
        "api_origin": "https://example.execute-api.us-east-2.amazonaws.com",
        "toolchain": {"provider_lock_sha256": "a" * 64},
        "terraform_configuration_sha256": "b" * 64,
        "changed_services": ["auth", "core"],
        "services": services,
        "layer": {
            "filename": "gootip-infra/rds-ca-layer.zip",
            "sha256": layer_sha,
            "s3_key": f"releases/dev/{commit}/rds-ca-layer/{layer_sha}/rds-ca-layer.zip",
            "s3_version_id": None,
        },
    }


def active_from_candidate(candidate: dict) -> dict:
    active = json.loads(json.dumps(candidate))
    active["record_type"] = "active_release"
    active["aws_account_id"] = "123456789012"
    for service in active["services"].values():
        service["function_version"] = "5"
        for artifact in service["artifacts"].values():
            artifact["s3_version_id"] = artifact["s3_version_id"] or "artifact-version"
    active["layer"]["s3_version_id"] = (
        active["layer"]["s3_version_id"] or "layer-version"
    )
    return active


class PublishReleaseArtifactTests(unittest.TestCase):
    def test_list_prefixes_match_artifact_and_candidate_keys_only(self):
        allowed_patterns = [
            "releases/dev/*/auth/*/lambda.zip",
            "releases/dev/*/auth/*/migration-lambda.zip",
            "releases/dev/*/core/*/lambda.zip",
            "releases/dev/*/core/*/migration-lambda.zip",
            "releases/dev/*/rds-ca-layer/*/rds-ca-layer.zip",
            "releases/dev/candidates/*/*/*.json",
        ]
        commit = "a" * 40
        digest = "b" * 64
        actual_prefixes = [
            f"releases/dev/{commit}/auth/{digest}/lambda.zip",
            f"releases/dev/{commit}/auth/{digest}/migration-lambda.zip",
            f"releases/dev/{commit}/core/{digest}/lambda.zip",
            f"releases/dev/{commit}/core/{digest}/migration-lambda.zip",
            f"releases/dev/{commit}/rds-ca-layer/{digest}/rds-ca-layer.zip",
            f"releases/dev/candidates/{commit}/123/{digest}.json",
        ]
        unrelated_prefixes = [
            publisher.ACTIVE_RELEASE_KEY,
            f"releases/dev/{commit}/other/{digest}/lambda.zip",
            f"releases/dev/candidates/{commit}/123/{digest}.txt",
        ]

        for prefix in actual_prefixes:
            self.assertTrue(any(fnmatch.fnmatchcase(prefix, pattern) for pattern in allowed_patterns), prefix)
        for prefix in unrelated_prefixes:
            self.assertFalse(any(fnmatch.fnmatchcase(prefix, pattern) for pattern in allowed_patterns), prefix)

        client = publisher.AwsCliS3()
        with patch.object(
            client,
            "_run",
            return_value=subprocess.CompletedProcess(
                [], 0, json.dumps({"Contents": []}), ""
            ),
        ) as run:
            client.list_keys("bucket", actual_prefixes[-1])
        self.assertEqual(run.call_args.args[0][run.call_args.args[0].index("--prefix") + 1], actual_prefixes[-1])

    def test_publishes_objects_and_records_returned_versions(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            candidate = make_candidate(root, "a" * 40, "101")
            candidate_path = root / "candidate.json"
            candidate_path.write_text(json.dumps(candidate))
            validated = publisher.validate_candidate(
                candidate_path, root, "a" * 40, "101"
            )
            s3 = FakeS3()

            published, key, digest, version_id = publisher.publish_candidate(
                validated, root, s3, "artifacts-test", "123456789012", "example/Gootip"
            )

            self.assertEqual(s3.puts, 6)
            self.assertEqual(version_id, "version-6")
            self.assertTrue(key.startswith("releases/dev/candidates/" + "a" * 40 + "/101/"))
            self.assertEqual(Path(key).stem, digest)
            for service in published["services"].values():
                for artifact in service["artifacts"].values():
                    self.assertIn(
                        artifact["s3_version_id"],
                        [
                            version
                            for version, _ in s3.objects[
                                ("artifacts-test", artifact["s3_key"])
                            ]
                        ],
                    )
            self.assertIn(
                published["layer"]["s3_version_id"],
                [
                    version
                    for version, _ in s3.objects[
                        ("artifacts-test", published["layer"]["s3_key"])
                    ]
                ],
            )
            stored = s3.objects[("artifacts-test", key)][0][1]
            self.assertEqual(json.loads(stored)["candidate_identity"]["aws_account_id"], "123456789012")

    def test_reuses_identical_content_addressed_object_without_put(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "artifact.zip"
            path.write_bytes(b"verified bytes")
            digest = publisher.sha256_file(path)
            s3 = FakeS3()
            s3.add_object("bucket", "releases/dev/key", "prior-version", path.read_bytes())

            version = publisher.publish_content_addressed_file(
                s3, "bucket", "releases/dev/key", path, digest, "application/zip"
            )

            self.assertEqual(version, "prior-version")
            self.assertEqual(s3.puts, 0)

    def test_rejects_existing_object_with_wrong_bytes(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "artifact.zip"
            path.write_bytes(b"expected bytes")
            s3 = FakeS3()
            s3.add_object("bucket", "releases/dev/key", "wrong-version", b"wrong bytes")

            with self.assertRaisesRegex(RuntimeError, "content hash mismatch"):
                publisher.publish_content_addressed_file(
                    s3,
                    "bucket",
                    "releases/dev/key",
                    path,
                    publisher.sha256_file(path),
                    "application/zip",
                )
            self.assertEqual(s3.puts, 0)

    def test_rejects_bytes_that_change_after_upload(self):
        class CorruptingS3(FakeS3):
            def put_object(self, bucket, key, path, content_type):
                result = super().put_object(bucket, key, path, content_type)
                self.objects[(bucket, key)][-1] = (result["VersionId"], b"corrupt")
                return result

        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "artifact.zip"
            path.write_bytes(b"expected bytes")
            with self.assertRaisesRegex(RuntimeError, "content hash mismatch"):
                publisher.publish_content_addressed_file(
                    CorruptingS3(),
                    "bucket",
                    "releases/dev/key",
                    path,
                    publisher.sha256_file(path),
                    "application/zip",
                )

    @patch("publish_release_artifacts.subprocess.run")
    def test_access_denied_is_never_treated_as_missing(self, run):
        client = publisher.AwsCliS3()
        run.return_value = subprocess.CompletedProcess(
            [], 1, "", "An error occurred (NoSuchKey) when calling GetObject"
        )
        self.assertIsNone(client.get_object("bucket", "key", Path("unused")))
        run.return_value = subprocess.CompletedProcess(
            [], 1, "", "An error occurred (AccessDenied) when calling GetObject"
        )
        with self.assertRaisesRegex(RuntimeError, "GetObject failed"):
            client.get_object("bucket", publisher.ACTIVE_RELEASE_KEY, Path("unused"))

    def test_candidate_hash_mismatch_fails_local_validation(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            candidate = make_candidate(root, "a" * 40, "101")
            candidate_path = root / "candidate.json"
            candidate_path.write_text(json.dumps(candidate))
            archive = root / "gootip-auth/lambda.zip"
            archive.write_bytes(b"tampered")
            with self.assertRaisesRegex(ValueError, "artifact identity/hash mismatch"):
                publisher.validate_candidate(candidate_path, root, "a" * 40, "101")

    def test_missing_active_pointer_is_allowed_but_access_denied_is_not(self):
        s3 = FakeS3()
        self.assertEqual(
            publisher.read_active_release(s3, "bucket", "123456789012"),
            (None, None, None),
        )
        s3.add_object(
            "bucket",
            publisher.ACTIVE_RELEASE_KEY + ".unrelated",
            "other-version",
            b"not the active pointer",
        )
        self.assertEqual(
            publisher.read_active_release(s3, "bucket", "123456789012"),
            (None, None, None),
        )
        s3.list_errors[publisher.ACTIVE_RELEASE_KEY] = RuntimeError(
            "ListObjects AccessDenied"
        )
        with self.assertRaisesRegex(RuntimeError, "AccessDenied"):
            publisher.read_active_release(s3, "bucket", "123456789012")

    def test_present_active_pointer_is_read_and_validated(self):
        with tempfile.TemporaryDirectory() as directory:
            candidate = make_candidate(Path(directory), "a" * 40, "101")
            active = active_from_candidate(candidate)
            payload = json.dumps(active).encode()
            s3 = FakeS3()
            s3.add_object(
                "bucket",
                publisher.ACTIVE_RELEASE_KEY,
                "active-version",
                payload,
            )
            record, digest, version_id = publisher.read_active_release(
                s3, "bucket", "123456789012"
            )
        self.assertEqual(record["record_type"], "active_release")
        self.assertEqual(digest, hashlib.sha256(payload).hexdigest())
        self.assertEqual(version_id, "active-version")

    def test_malformed_active_pointer_stops_publication(self):
        s3 = FakeS3()
        s3.add_object(
            "bucket",
            publisher.ACTIVE_RELEASE_KEY,
            "active-version",
            b'{"record_type":"not-active"}',
        )
        with self.assertRaisesRegex(ValueError, "active-release record"):
            publisher.read_active_release(s3, "bucket", "123456789012")

    def test_unchanged_services_reuse_active_versions(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            first = make_candidate(root, "a" * 40, "101")
            s3 = FakeS3()
            published, _, _, _ = publisher.publish_candidate(
                first, root, s3, "bucket", "123456789012", "example/Gootip"
            )
            active = active_from_candidate(published)
            active_body = json.dumps(active).encode()
            s3.add_object("bucket", publisher.ACTIVE_RELEASE_KEY, "active-version", active_body)

            next_candidate = make_candidate(root, "c" * 40, "102")
            before = s3.puts
            next_published, _, _, _ = publisher.publish_candidate(
                next_candidate, root, s3, "bucket", "123456789012", "example/Gootip"
            )

            self.assertEqual(s3.puts, before + 1)
            self.assertEqual(next_published["changed_services"], [])
            self.assertEqual(next_published["previous_active_record_sha256"], hashlib.sha256(active_body).hexdigest())
            self.assertEqual(
                next_published["previous_active_record_version_id"], "active-version"
            )
            for service_name, service in next_published["services"].items():
                old_service = published["services"][service_name]
                self.assertEqual(service["function_version"], "5")
                for artifact_name, artifact in service["artifacts"].items():
                    old_artifact = old_service["artifacts"][artifact_name]
                    self.assertEqual(artifact["s3_key"], old_artifact["s3_key"])
                    self.assertEqual(artifact["s3_version_id"], old_artifact["s3_version_id"])
            self.assertEqual(next_published["layer"]["s3_key"], published["layer"]["s3_key"])
            self.assertEqual(
                next_published["layer"]["s3_version_id"],
                published["layer"]["s3_version_id"],
            )

    def test_changed_migration_artifact_marks_service_changed(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            first = make_candidate(root, "a" * 40, "101")
            s3 = FakeS3()
            published, _, _, _ = publisher.publish_candidate(
                first, root, s3, "bucket", "123456789012", "example/Gootip"
            )
            active = active_from_candidate(published)
            s3.add_object(
                "bucket",
                publisher.ACTIVE_RELEASE_KEY,
                "active-version",
                json.dumps(active).encode(),
            )

            next_candidate = make_candidate(root, "c" * 40, "102")
            migration_path = root / "gootip-core/migration-lambda.zip"
            with zipfile.ZipFile(migration_path) as archive:
                entries = {
                    item.filename: archive.read(item.filename)
                    for item in archive.infolist()
                }
            entries["dist/migrations/manifest.json"] = b'{"commit_sha":"new"}'
            with zipfile.ZipFile(migration_path, "w") as archive:
                for name, body in entries.items():
                    archive.writestr(name, body)
            migration = next_candidate["services"]["core"]["artifacts"][
                "migration"
            ]
            migration["sha256"] = publisher.sha256_file(migration_path)
            migration["s3_key"] = (
                f"releases/dev/{next_candidate['commit_sha']}/core/"
                f"{migration['sha256']}/migration-lambda.zip"
            )

            next_published, _, _, _ = publisher.publish_candidate(
                next_candidate, root, s3, "bucket", "123456789012", "example/Gootip"
            )

        self.assertEqual(next_published["changed_services"], ["core"])
        self.assertEqual(
            next_published["services"]["auth"]["function_version"], "5"
        )
        self.assertIsNone(
            next_published["services"]["core"]["function_version"]
        )
        self.assertEqual(
            next_published["services"]["core"]["artifacts"]["migration"][
                "sha256"
            ],
            migration["sha256"],
        )


if __name__ == "__main__":
    unittest.main()
