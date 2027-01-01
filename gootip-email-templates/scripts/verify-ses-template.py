import argparse
import json
import os
import subprocess
from email import policy
from email.parser import Parser
from pathlib import Path


ARTIFACT = Path(__file__).resolve().parents[1] / "dist/auth/cms-sign-in-code.json"
ENDPOINT = "http://127.0.0.1:4566"
CODE = "012345"
TEMPLATE_NAME = "cms-sign-in-code"


def ses(*args: str, dev: bool, allow_missing: bool = False) -> dict | None:
    target = ["--region", "us-east-2"]
    environment = {**os.environ, "AWS_IGNORE_CONFIGURED_ENDPOINT_URLS": "true"}
    if not dev:
        target = ["--endpoint-url", ENDPOINT, "--region", "us-east-1"]
        environment = {
            "PATH": os.environ["PATH"],
            "AWS_ACCESS_KEY_ID": "test",
            "AWS_SECRET_ACCESS_KEY": "test",
            "AWS_CONFIG_FILE": os.devnull,
            "AWS_SHARED_CREDENTIALS_FILE": os.devnull,
            "AWS_EC2_METADATA_DISABLED": "true",
            "AWS_MAX_ATTEMPTS": "1",
        }
    result = subprocess.run(
        [
            "aws",
            *target,
            "--no-cli-pager",
            "--output", "json",
            "--cli-connect-timeout", "5",
            "--cli-read-timeout", "10",
            "sesv2", *args,
        ],
        env=environment,
        text=True,
        capture_output=True,
    )
    if result.returncode:
        if allow_missing and "(NotFoundException)" in result.stderr:
            return None
        raise SystemExit(result.stderr.strip() or f"AWS CLI exited with {result.returncode}.")
    return json.loads(result.stdout) if result.stdout.strip() else {}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--publish-dev", type=Path, metavar="REVIEWED_ARTIFACT")
    options = parser.parse_args()
    dev = options.publish_dev is not None
    artifact = options.publish_dev.resolve() if dev else ARTIFACT
    template = json.loads(artifact.read_text(encoding="utf-8"))
    name = template["TemplateName"]
    if name != TEMPLATE_NAME:
        raise SystemExit(f"Expected template name {TEMPLATE_NAME}.")
    stored = ses("get-email-template", "--template-name", name, dev=dev, allow_missing=True)
    if stored is None:
        ses("create-email-template", "--cli-input-json", artifact.as_uri(), dev=dev)
    elif dev and stored["TemplateContent"] != template["TemplateContent"]:
        ses("update-email-template", "--cli-input-json", artifact.as_uri(), dev=dev)

    stored = ses("get-email-template", "--template-name", name, dev=dev)
    if stored["TemplateContent"] != template["TemplateContent"]:
        raise SystemExit(f"Stored template {name} differs from the build artifact.")

    rendered = ses(
        "test-render-email-template",
        "--template-name", name,
        "--template-data", json.dumps({"otp": CODE}),
        dev=dev,
    )
    message = Parser(policy=policy.default).parsestr(rendered["RenderedTemplate"])
    if message["Subject"] != template["TemplateContent"]["Subject"]:
        raise SystemExit("Rendered email has an unexpected subject.")

    for subtype in ("plain", "html"):
        part = message.get_body(preferencelist=(subtype,))
        if part is None:
            raise SystemExit(f"Rendered email has no text/{subtype} part.")
        body = part.get_content()
        if CODE not in body or "{{otp}}" in body:
            raise SystemExit(f"Rendered text/{subtype} did not substitute the synthetic code.")

    target = "SES dev" if dev else "Floci"
    print(f"{target} rendered {name} with {CODE} in text/plain and text/html.")


if __name__ == "__main__":
    main()
