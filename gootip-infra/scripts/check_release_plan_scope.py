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
        "aws_apigatewayv2_api.main[0]",
        "aws_apigatewayv2_authorizer.jwt[0]",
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
            or not _resource_update_is_approved(change)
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


def _resource_update_is_approved(change: dict) -> bool:
    address = change.get("address")
    if address not in {
        "aws_apigatewayv2_api.main[0]",
        "aws_apigatewayv2_authorizer.jwt[0]",
    }:
        return True

    before = change.get("change", {}).get("before")
    after = change.get("change", {}).get("after")
    if not isinstance(before, dict) or not isinstance(after, dict):
        return False

    if address == "aws_apigatewayv2_api.main[0]":
        field = "cors_configuration"
        expected_before = ["http://localhost:3000"]
        expected_after = ["https://local.gootip:3001"]
        return _single_configuration_change_matches(
            before,
            after,
            field,
            "allow_origins",
            expected_before,
            expected_after,
        )

    return _single_configuration_change_matches(
        before,
        after,
        "jwt_configuration",
        "audience",
        ["gootip-auth-dev"],
        ["urn:gootip:core:dev"],
        preserve_issuer=True,
    )


def _single_configuration_change_matches(
    before: dict,
    after: dict,
    field: str,
    changed_key: str,
    expected_before: object,
    expected_after: object,
    *,
    preserve_issuer: bool = False,
) -> bool:
    if {key: value for key, value in before.items() if key != field} != {
        key: value for key, value in after.items() if key != field
    }:
        return False
    before_config = before.get(field)
    after_config = after.get(field)
    if (
        not isinstance(before_config, list)
        or len(before_config) != 1
        or not isinstance(before_config[0], dict)
        or not isinstance(after_config, list)
        or len(after_config) != 1
        or not isinstance(after_config[0], dict)
    ):
        return False
    before_entry = before_config[0]
    after_entry = after_config[0]
    if before_entry.get(changed_key) != expected_before:
        return False
    if after_entry.get(changed_key) != expected_after:
        return False
    if preserve_issuer and before_entry.get("issuer") != after_entry.get("issuer"):
        return False
    return {
        key: value for key, value in before_entry.items() if key != changed_key
    } == {key: value for key, value in after_entry.items() if key != changed_key}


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
            or not _resource_update_is_approved(change)
        ):
            unexpected.append(
                {
                    "address": str(change.get("address", "<unknown>")),
                    "actions": [
                        action for action in actions if isinstance(action, str)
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
                json.dumps(diagnostic, sort_keys=True, separators=(",", ":")) + "\n"
            )
        print(f"release plan scope rejected: {error}", file=sys.stderr)
        return 1
    print(f"{args.phase} plan is within its allowed update-only resource scope.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
