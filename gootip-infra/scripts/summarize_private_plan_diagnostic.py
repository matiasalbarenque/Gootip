"""Print a sanitized summary of a private Terraform plan diagnostic."""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path


AWS_OPERATION_RE = re.compile(
    r"operation error\s+([A-Za-z0-9]+):\s*([A-Za-z0-9]+)", re.IGNORECASE
)
SCOPE_ADDRESS_RE = re.compile(r"^[A-Za-z0-9_.\-\[\]\"]{1,250}$")
SCOPE_NAME_RE = re.compile(r"^[A-Za-z0-9_-]{1,128}$")
SCOPE_ACTIONS = {"create", "update", "delete", "read", "no-op", "forget"}
IAM_ACTION_RE = re.compile(
    r"not authorized to perform:\s*([A-Za-z0-9:*]+)", re.IGNORECASE
)
RESOURCE_ADDRESS_RE = re.compile(
    r"^\s*with\s+((?:module\.[A-Za-z0-9_-]+\.)*"
    r"aws_[A-Za-z0-9_]+\.[A-Za-z0-9_-]+)",
    re.MULTILINE,
)


def summarize_diagnostic(contents: str) -> str:
    try:
        structured = json.loads(contents)
    except json.JSONDecodeError:
        structured = None
    if isinstance(structured, dict) and structured.get("phase") in {
        "prepare",
        "activate",
    }:
        unexpected = structured.get("unexpected_resources", [])
        outputs = structured.get("changed_output_names", [])
        lines = ["Cause: release plan exceeded its approved phase scope."]
        if unexpected:
            resources = []
            for item in unexpected:
                if not isinstance(item, dict):
                    continue
                address = item.get("address", "")
                if not isinstance(address, str) or not SCOPE_ADDRESS_RE.fullmatch(
                    address
                ):
                    address = "unknown"
                actions = item.get("actions", [])
                safe_actions = sorted(
                    action
                    for action in actions
                    if isinstance(action, str) and action in SCOPE_ACTIONS
                ) if isinstance(actions, list) else []
                resources.append(
                    f"{address} ({', '.join(safe_actions) or 'unknown action'})"
                )
            resources.sort()
            if resources:
                lines.append("Out-of-scope resource action(s): " + "; ".join(resources) + ".")
        if outputs:
            safe_outputs = sorted(
                name
                for name in outputs
                if isinstance(name, str) and SCOPE_NAME_RE.fullmatch(name)
            )
            if safe_outputs:
                lines.append("Changed output name(s): " + ", ".join(safe_outputs) + ".")
        error_code = structured.get("aws_error_code")
        if error_code:
            lines.append(f"Sanitized AWS error code: {error_code}.")
        else:
            lines.append("Sanitized AWS error code: none (scope check, not an AWS denial).")
        return "\n".join(lines)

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
