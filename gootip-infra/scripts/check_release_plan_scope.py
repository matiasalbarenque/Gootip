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
    if unexpected or plan.get("output_changes"):
        raise ValueError("release plan exceeds the approved phase scope")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--plan-json", type=Path, required=True)
    parser.add_argument("--phase", choices=tuple(ALLOWED_ACTIONS), required=True)
    args = parser.parse_args()
    try:
        check_plan(json.loads(args.plan_json.read_text()), args.phase)
    except (OSError, json.JSONDecodeError, ValueError) as error:
        print(f"release plan scope rejected: {error}", file=sys.stderr)
        return 1
    print(f"{args.phase} plan is within its allowed update-only resource scope.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
