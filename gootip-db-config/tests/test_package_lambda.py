from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
import zipfile
from pathlib import Path

PACKAGE_SCRIPT = Path(__file__).resolve().parents[1] / "scripts/package_lambda.sh"


def test_package_lambda_is_reproducible():
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        (root / "scripts").mkdir()
        (root / "src/gootip_db_config").mkdir(parents=True)
        shutil.copy2(PACKAGE_SCRIPT, root / "scripts/package_lambda.sh")
        (root / "requirements.txt").write_text("fixture-dependency\n")
        (root / "src/gootip_db_config/handler.py").write_text("def handler(): pass\n")
        (root / "src/gootip_db_config/ignored.pyc").write_bytes(b"not packaged")
        mock_bin = root / "bin"
        mock_bin.mkdir()
        fake_uv = mock_bin / "uv"
        fake_uv.write_text(
            "#!/usr/bin/env python3\n"
            "import pathlib, sys\n"
            "target = pathlib.Path(sys.argv[sys.argv.index('--target') + 1])\n"
            "target.mkdir(parents=True, exist_ok=True)\n"
            "(target / 'fixture_dependency.py').write_text('fixture = True\\n')\n"
        )
        fake_uv.chmod(0o755)
        env = {**os.environ, "PATH": f"{mock_bin}{os.pathsep}{os.environ['PATH']}"}

        for _ in range(2):
            result = subprocess.run(
                [str(root / "scripts/package_lambda.sh")],
                capture_output=True,
                text=True,
                env=env,
            )
            assert result.returncode == 0, result.stderr
            archive = (root / "lambda.zip").read_bytes()
            if _ == 0:
                first_archive = archive
            else:
                assert archive == first_archive

        with zipfile.ZipFile(root / "lambda.zip") as archive:
            assert not any(name.endswith("ignored.pyc") for name in archive.namelist())
            assert all(info.date_time == (1980, 1, 1, 0, 0, 0) for info in archive.infolist())
