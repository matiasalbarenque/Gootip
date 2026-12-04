#!/usr/bin/env python3
"""Download the exact deployed $LATEST ZIPs for the SPEC 11 adoption plan."""

from __future__ import annotations

import argparse
import base64
import hashlib
import json
import os
import subprocess
import sys
import urllib.parse
import urllib.request
from pathlib import Path


ACCOUNT_ID = "254234664925"
REGION = "us-east-2"
FUNCTIONS = {
    "auth": ("gootip-auth-dev", "gootip-auth"),
    "core": ("gootip-core-dev", "gootip-core"),
    "db-config": ("lambda_db_config", "gootip-db-config"),
}


class FetchError(ValueError):
    pass


def validate_payload(service: str, payload: dict) -> tuple[str, str]:
    function_name, _ = FUNCTIONS[service]
    config = payload.get("Configuration", {})
    expected_arn = f"arn:aws:lambda:{REGION}:{ACCOUNT_ID}:function:{function_name}"
    if (
        config.get("FunctionArn") != expected_arn
        or config.get("Version") != "$LATEST"
        or not config.get("CodeSha256")
    ):
        raise FetchError("Lambda response did not match the exact dev function")
    location = payload.get("Code", {}).get("Location")
    parsed = urllib.parse.urlparse(location or "")
    if (
        parsed.scheme != "https"
        or not parsed.hostname
        or not parsed.hostname.endswith(".amazonaws.com")
    ):
        raise FetchError("Lambda returned an invalid package location")
    return location, config["CodeSha256"]


def download(service: str, destination: Path) -> str:
    function_name, expected_parent = FUNCTIONS[service]
    if destination.name != "lambda.zip" or destination.parent.name != expected_parent:
        raise FetchError("package destination is not the canonical service ZIP path")
    result = subprocess.run(
        [
            "aws",
            "lambda",
            "get-function",
            "--function-name",
            function_name,
            "--region",
            REGION,
            "--output",
            "json",
        ],
        check=True,
        capture_output=True,
        text=True,
    )
    location, expected_sha = validate_payload(service, json.loads(result.stdout))
    destination.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(destination, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        with (
            os.fdopen(fd, "wb") as output,
            urllib.request.urlopen(location, timeout=60) as response,
        ):
            while chunk := response.read(1024 * 1024):
                output.write(chunk)
    except BaseException:
        destination.unlink(missing_ok=True)
        raise
    digest = base64.b64encode(
        hashlib.sha256(destination.read_bytes()).digest()
    ).decode()
    if digest != expected_sha:
        destination.unlink(missing_ok=True)
        raise FetchError("downloaded package did not match Lambda CodeSha256")
    return hashlib.sha256(destination.read_bytes()).hexdigest()


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--auth-output", type=Path)
    parser.add_argument("--core-output", type=Path)
    parser.add_argument("--db-config-output", type=Path)
    args = parser.parse_args()
    outputs = tuple(
        (service, destination)
        for service, destination in (
            ("auth", args.auth_output),
            ("core", args.core_output),
            ("db-config", args.db_config_output),
        )
        if destination is not None
    )
    if not outputs:
        parser.error("at least one package output is required")
    try:
        for service, destination in outputs:
            digest = download(service, destination)
            print(f"{service}: exact deployed package verified ({digest})")
    except (
        OSError,
        json.JSONDecodeError,
        subprocess.CalledProcessError,
        FetchError,
    ):
        print(
            "Live Lambda package staging failed; private details were withheld.",
            file=sys.stderr,
        )
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
