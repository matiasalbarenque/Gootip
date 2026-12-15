from __future__ import annotations

import hashlib
import json
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SCRIPTS))
sys.path.insert(0, str(SCRIPTS / "tests"))

import release_candidate
from test_publish_release_artifacts import make_candidate


class MemoryS3:
    def __init__(self):
        self.objects: dict[tuple[str, str, str], bytes] = {}

    def get_object(self, bucket, key, path, version_id=None):
        body = self.objects.get((bucket, key, version_id))
        if body is None:
            return None
        path.write_bytes(body)
        return {"VersionId": version_id}


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


class ReleaseCandidateTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        source = self.root / "source"
        self.s3 = MemoryS3()
        self.commit = "a" * 40
        self.candidate = make_candidate(source, self.commit, "101")
        self.candidate["aws_account_id"] = release_candidate.ACCOUNT_ID
        baseline, baseline_sha = release_candidate.publisher.read_adopted_baseline()
        self.candidate["adopted_baseline_sha256"] = baseline_sha
        self.candidate["api_origin"] = baseline["api_origin"]
        for service, service_data in self.candidate["services"].items():
            for artifact in service_data["artifacts"].values():
                artifact["s3_version_id"] = f"{service}-{artifact['filename']}-v1"
                source_path = (
                    source
                    / release_candidate.verifier.SERVICES[service]["directory"]
                    / artifact["filename"]
                )
                self.s3.objects[
                    (
                        release_candidate.BUCKET,
                        artifact["s3_key"],
                        artifact["s3_version_id"],
                    )
                ] = source_path.read_bytes()
        layer = self.candidate["layer"]
        layer["s3_version_id"] = "layer-v1"
        self.s3.objects[
            (release_candidate.BUCKET, layer["s3_key"], layer["s3_version_id"])
        ] = (source / layer["filename"]).read_bytes()

        record_bytes = json.dumps(self.candidate, sort_keys=True).encode()
        self.record_sha = sha256(record_bytes)
        self.record_key = (
            f"releases/dev/candidates/{self.commit}/101/{self.record_sha}.json"
        )
        self.s3.objects[(release_candidate.BUCKET, self.record_key, "candidate-v1")] = (
            record_bytes
        )

    def fetch(self, **overrides):
        args = {
            "candidate_key": self.record_key,
            "candidate_version_id": "candidate-v1",
            "candidate_sha256": self.record_sha,
            "expected_commit": self.commit,
            "artifact_root": self.root / "download",
        }
        args.update(overrides)
        return release_candidate.fetch_candidate(self.s3, **args)

    def test_fetches_every_exact_version_and_hash(self):
        candidate = self.fetch()
        self.assertEqual(candidate["workflow_run_id"], "101")
        self.assertEqual(candidate["aws_account_id"], release_candidate.ACCOUNT_ID)
        layer = self.root / "download/gootip-infra/rds-ca-layer.zip"
        self.assertEqual(
            layer.with_name(layer.name + ".sha256").read_text(),
            f"{sha256(layer.read_bytes())}  rds-ca-layer.zip\n",
        )
        for service, config in release_candidate.verifier.SERVICES.items():
            for name, (filename, _, _) in config["artifacts"].items():
                path = self.root / "download" / config["directory"] / filename
                self.assertEqual(
                    sha256(path.read_bytes()),
                    candidate["services"][service]["artifacts"][name]["sha256"],
                )

    def test_rejects_candidate_record_identity_mismatch(self):
        with self.assertRaisesRegex(ValueError, "candidate identity"):
            self.fetch(expected_commit="b" * 40)

    def test_rejects_record_version_or_digest_mismatch(self):
        with self.assertRaisesRegex(ValueError, "VersionId mismatch"):
            self.fetch(candidate_version_id="other-version")
        self.s3.objects[(release_candidate.BUCKET, self.record_key, "candidate-v1")] = (
            b"tampered"
        )
        with self.assertRaisesRegex(ValueError, "SHA-256 mismatch"):
            self.fetch()

    def test_rejects_artifact_version_or_bytes_mismatch(self):
        artifact = self.candidate["services"]["auth"]["artifacts"]["api"]
        del self.s3.objects[
            (release_candidate.BUCKET, artifact["s3_key"], artifact["s3_version_id"])
        ]
        with self.assertRaisesRegex(ValueError, "VersionId mismatch"):
            self.fetch()

        self.setUp()
        artifact = self.candidate["services"]["auth"]["artifacts"]["api"]
        self.s3.objects[
            (release_candidate.BUCKET, artifact["s3_key"], artifact["s3_version_id"])
        ] = b"tampered"
        with self.assertRaisesRegex(ValueError, "SHA-256 mismatch"):
            self.fetch()

    def test_rejects_noncanonical_candidate_key(self):
        with self.assertRaisesRegex(ValueError, "candidate identity"):
            self.fetch(candidate_key="releases/dev/candidates/other.json")

    def test_fetches_reused_content_addressed_layer_from_prior_commit(self):
        layer = self.candidate["layer"]
        old_key = layer["s3_key"]
        key = f"releases/dev/{'b' * 40}/rds-ca-layer/{layer['sha256']}/rds-ca-layer.zip"
        layer["s3_key"] = key
        body = self.s3.objects.pop((release_candidate.BUCKET, old_key, "layer-v1"))
        self.s3.objects[(release_candidate.BUCKET, key, "layer-v1")] = body

        record_bytes = json.dumps(self.candidate, sort_keys=True).encode()
        record_sha = sha256(record_bytes)
        record_key = f"releases/dev/candidates/{self.commit}/101/{record_sha}.json"
        self.s3.objects[(release_candidate.BUCKET, record_key, "candidate-v2")] = (
            record_bytes
        )

        candidate = self.fetch(
            candidate_key=record_key,
            candidate_version_id="candidate-v2",
            candidate_sha256=record_sha,
        )
        self.assertEqual(candidate["layer"]["s3_key"], key)

    def test_rejects_noncanonical_or_mismatched_content_addressed_key(self):
        digest = self.candidate["layer"]["sha256"]
        self.assertFalse(
            release_candidate.verifier.content_addressed_s3_key_matches(
                f"releases/dev/not-a-commit/rds-ca-layer/{digest}/rds-ca-layer.zip",
                "rds-ca-layer",
                digest,
                "rds-ca-layer.zip",
            )
        )
        self.assertFalse(
            release_candidate.verifier.content_addressed_s3_key_matches(
                f"releases/dev/{'b' * 40}/rds-ca-layer/{'0' * 64}/rds-ca-layer.zip",
                "rds-ca-layer",
                digest,
                "rds-ca-layer.zip",
            )
        )


if __name__ == "__main__":
    unittest.main()
