from __future__ import annotations

import hashlib
import os
import shutil
import subprocess
import tempfile
import unittest
import zipfile
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[1]


class RdsCaBundleTests(unittest.TestCase):
    def _prepare_packager(self, root: Path, expected_sha256: str) -> Path:
        scripts = root / "scripts"
        mock_bin = root / "bin"
        scripts.mkdir()
        mock_bin.mkdir()
        shutil.copy(SCRIPTS / "package_rds_ca_layer.sh", scripts)
        shutil.copy(SCRIPTS / "verify_rds_ca_layer.sh", scripts)
        (scripts / "rds-ca-bundle.sha256").write_text(expected_sha256 + "\n")

        fake_curl = mock_bin / "curl"
        fake_curl.write_text("#!/bin/sh\ncp \"$MOCK_CA_BUNDLE\" \"$7\"\n")
        fake_curl.chmod(0o755)
        return mock_bin

    def _run_packager(self, root: Path, mock_bin: Path, bundle: Path):
        return subprocess.run(
            [str(root / "scripts/package_rds_ca_layer.sh")],
            capture_output=True,
            text=True,
            env={
                **os.environ,
                "PATH": f"{mock_bin}{os.pathsep}{os.environ['PATH']}",
                "MOCK_CA_BUNDLE": str(bundle),
            },
        )

    def test_packaging_rejects_bundle_with_wrong_pinned_checksum(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            bundle = root / "downloaded.pem"
            bundle.write_text(
                "-----BEGIN CERTIFICATE-----\nnot-the-approved-bundle\n"
                "-----END CERTIFICATE-----\n"
            )
            mock_bin = self._prepare_packager(root, "0" * 64)

            result = self._run_packager(root, mock_bin, bundle)

            self.assertNotEqual(result.returncode, 0)
            self.assertIn("RDS CA bundle checksum mismatch", result.stderr)
            self.assertFalse((root / "rds-ca-layer.zip").exists())
            self.assertFalse((root / "rds-ca-layer.zip.sha256").exists())

    def test_packaging_is_reproducible_for_the_pinned_bundle(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            bundle = root / "approved.pem"
            bundle.write_text(
                "-----BEGIN CERTIFICATE-----\napproved-fixture\n"
                "-----END CERTIFICATE-----\n"
            )
            expected = hashlib.sha256(bundle.read_bytes()).hexdigest()
            mock_bin = self._prepare_packager(root, expected)

            first = self._run_packager(root, mock_bin, bundle)
            self.assertEqual(first.returncode, 0, first.stderr)
            archive_path = root / "rds-ca-layer.zip"
            first_bytes = archive_path.read_bytes()
            with zipfile.ZipFile(archive_path) as archive:
                self.assertEqual(archive.namelist(), ["certs/rds-ca-bundle.pem"])
                self.assertEqual(archive.read(archive.namelist()[0]), bundle.read_bytes())

            second = self._run_packager(root, mock_bin, bundle)
            self.assertEqual(second.returncode, 0, second.stderr)
            self.assertEqual(archive_path.read_bytes(), first_bytes)


if __name__ == "__main__":
    unittest.main()
