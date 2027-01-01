import json
import os
import subprocess
from email import policy
from email.parser import Parser
from pathlib import Path


ARTIFACT = Path(__file__).resolve().parents[1] / "dist/auth/cms-sign-in-code.json"
ENDPOINT = "http://127.0.0.1:4566"
CODE = "012345"


def local_ses(*args: str) -> dict:
    result = subprocess.run(
        [
            "aws",
            "--endpoint-url", ENDPOINT,
            "--region", "us-east-1",
            "--no-cli-pager",
            "--output", "json",
            "--cli-connect-timeout", "5",
            "--cli-read-timeout", "10",
            "sesv2", *args,
        ],
        env={
            "PATH": os.environ["PATH"],
            "AWS_ACCESS_KEY_ID": "test",
            "AWS_SECRET_ACCESS_KEY": "test",
            "AWS_CONFIG_FILE": os.devnull,
            "AWS_SHARED_CREDENTIALS_FILE": os.devnull,
            "AWS_EC2_METADATA_DISABLED": "true",
            "AWS_MAX_ATTEMPTS": "1",
        },
        check=True,
        text=True,
        stdout=subprocess.PIPE,
    )
    return json.loads(result.stdout) if result.stdout.strip() else {}


def main() -> None:
    template = json.loads(ARTIFACT.read_text(encoding="utf-8"))
    name = template["TemplateName"]
    registered = local_ses("list-email-templates")["TemplatesMetadata"]
    if not any(entry["TemplateName"] == name for entry in registered):
        local_ses("create-email-template", "--cli-input-json", ARTIFACT.as_uri())

    stored = local_ses("get-email-template", "--template-name", name)
    if stored["TemplateContent"] != template["TemplateContent"]:
        raise SystemExit(f"Local template {name} differs from the build artifact.")

    rendered = local_ses(
        "test-render-email-template",
        "--template-name", name,
        "--template-data", json.dumps({"otp": CODE}),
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

    print(f"Floci rendered {name} with {CODE} in text/plain and text/html.")


if __name__ == "__main__":
    main()
