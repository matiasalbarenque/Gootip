"""Reject release plans outside the narrowly reviewed phase resource set."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path


ALLOWED_ACTIONS = {
    "prepare": {
        "aws_lambda_function.gootip_auth[0]",
        "aws_lambda_function.gootip_core[0]",
        "aws_lambda_function.auth_migrations[0]",
        "aws_lambda_function.core_migrations[0]",
        "aws_lambda_alias.auth_migrations_deployment[0]",
        "aws_lambda_alias.core_migrations_deployment[0]",
    },
    "activate": {
        "aws_lambda_alias.gootip_auth_stable[0]",
        "aws_lambda_alias.gootip_core_stable[0]",
    },
}


def check_plan(plan: dict, phase: str) -> None:
    if phase not in ALLOWED_ACTIONS or not isinstance(plan, dict):
        raise ValueError("unsupported release plan phase")
    unexpected = []
    for change in plan.get("resource_changes", []):
        actions = change.get("change", {}).get("actions", [])
        if actions in ([], ["no-op"], ["read"]):
            continue
        if (
            change.get("address") not in ALLOWED_ACTIONS[phase]
            or actions != ["update"]
        ):
            unexpected.append(change.get("address", "<unknown>"))
    changed_outputs = [
        name
        for name, change in plan.get("output_changes", {}).items()
        if _output_change_is_unexpected(change)
    ]
    if unexpected or changed_outputs:
        raise ValueError("release plan exceeds the approved phase scope")


def _output_change_is_unexpected(change: object) -> bool:
    if not isinstance(change, dict):
        return True
    return (
        change.get("actions") != ["no-op"]
        or change.get("before_unknown") is True
        or change.get("after_unknown") is True
        or change.get("before") != change.get("after")
    )


def scope_diagnostic(plan: dict, phase: str) -> dict:
    """Return only resource addresses/actions and output names, never values."""
    unexpected = []
    for change in plan.get("resource_changes", []):
        actions = change.get("change", {}).get("actions", [])
        if actions in ([], ["no-op"], ["read"]):
            continue
        if (
            change.get("address") not in ALLOWED_ACTIONS.get(phase, set())
            or actions != ["update"]
        ):
            unexpected.append(
                {
                    "address": str(change.get("address", "<unknown>")),
                    "actions": [
                        action
                        for action in actions
                        if isinstance(action, str)
                    ],
                }
            )
    output_changes = plan.get("output_changes", {})
    return {
        "phase": phase,
        "unexpected_resources": unexpected,
        "changed_output_names": sorted(
            name
            for name, change in output_changes.items()
            if isinstance(name, str) and _output_change_is_unexpected(change)
        ),
        "aws_error_code": None,
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--plan-json", type=Path, required=True)
    parser.add_argument("--phase", choices=tuple(ALLOWED_ACTIONS), required=True)
    parser.add_argument("--diagnostic-output", type=Path)
    args = parser.parse_args()
    try:
        plan = json.loads(args.plan_json.read_text())
        check_plan(plan, args.phase)
    except (OSError, json.JSONDecodeError, ValueError) as error:
        if args.diagnostic_output and isinstance(locals().get("plan"), dict):
            diagnostic = scope_diagnostic(plan, args.phase)
            args.diagnostic_output.write_text(
                json.dumps(diagnostic, sort_keys=True, separators=(",", ":"))
                + "\n"
            )
        print(f"release plan scope rejected: {error}", file=sys.stderr)
        return 1
    print(f"{args.phase} plan is within its allowed update-only resource scope.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
