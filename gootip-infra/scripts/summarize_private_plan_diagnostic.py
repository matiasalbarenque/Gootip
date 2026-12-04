"""Print a sanitized summary of a private Terraform plan diagnostic."""

from __future__ import annotations

import re
import sys
from pathlib import Path


AWS_OPERATION_RE = re.compile(
    r"operation error\s+([A-Za-z0-9]+):\s*([A-Za-z0-9]+)", re.IGNORECASE
)
IAM_ACTION_RE = re.compile(
    r"not authorized to perform:\s*([A-Za-z0-9:*]+)", re.IGNORECASE
)
RESOURCE_ADDRESS_RE = re.compile(
    r"^\s*with\s+((?:module\.[A-Za-z0-9_-]+\.)*"
    r"aws_[A-Za-z0-9_]+\.[A-Za-z0-9_-]+)",
    re.MULTILINE,
)


def summarize_diagnostic(contents: str) -> str:
    lowered = contents.lower()
    if "accessdenied" in lowered or "not authorized to perform" in lowered:
        cause = "AWS authorization denied"
    elif "nosuchentity" in lowered or "notfound" in lowered:
        cause = "AWS resource or object not found"
    elif "timeout" in lowered or "timed out" in lowered:
        cause = "AWS API request timed out"
    elif "error:" in lowered:
        cause = "Terraform/provider error"
    else:
        cause = "Terraform plan failed; no recognized error signature"

    operations = sorted(
        {
            f"{service}.{operation}"
            for service, operation in AWS_OPERATION_RE.findall(contents)
        }
    )
    iam_actions = sorted(set(IAM_ACTION_RE.findall(contents)))
    resources = sorted(set(RESOURCE_ADDRESS_RE.findall(contents)))

    lines = [f"Cause: {cause}."]
    if operations:
        lines.append("AWS operation(s): " + ", ".join(operations) + ".")
    if iam_actions:
        lines.append("Denied IAM action(s): " + ", ".join(iam_actions) + ".")
    if resources:
        lines.append("Terraform resource(s): " + ", ".join(resources) + ".")
    return "\n".join(lines)


def main() -> int:
    if len(sys.argv) != 2:
        print(
            "Usage: summarize_private_plan_diagnostic.py <private-log>", file=sys.stderr
        )
        return 2
    try:
        contents = Path(sys.argv[1]).read_text(encoding="utf-8", errors="replace")
    except OSError:
        print("Private diagnostic could not be read.", file=sys.stderr)
        return 1
    print(summarize_diagnostic(contents))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
