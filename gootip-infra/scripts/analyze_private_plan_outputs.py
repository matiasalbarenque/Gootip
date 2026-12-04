"""Summarize changed Terraform outputs without printing their values."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

from check_release_plan_scope import ALLOWED_ACTIONS


def _is_true(value: Any) -> bool:
    return value is True


def _resource_for_reference(reference: str, addresses: set[str]) -> str | None:
    matches = [
        address
        for address in addresses
        if reference == address or reference.startswith(address + ".")
    ]
    return max(matches, key=len) if matches else None


def summarize_plan(plan: dict[str, Any], phase: str) -> str:
    allowed = ALLOWED_ACTIONS.get(phase, set())
    resource_changes = {
        change.get("address", "<unknown>"): change.get("change", {})
        for change in plan.get("resource_changes", [])
        if isinstance(change, dict)
    }
    actions_by_address = {
        address: change.get("actions", [])
        for address, change in resource_changes.items()
    }
    outputs = plan.get("output_changes", {})
    configured_outputs = (
        plan.get("configuration", {}).get("root_module", {}).get("outputs", {})
    )
    lines = [
        "Private Terraform output review (values intentionally omitted).",
        f"Phase: {phase}.",
    ]

    for name in sorted(outputs):
        change = outputs[name]
        if not isinstance(change, dict):
            continue
        before_unknown = _is_true(change.get("before_unknown"))
        after_unknown = _is_true(change.get("after_unknown"))
        before_sensitive = _is_true(change.get("before_sensitive"))
        after_sensitive = _is_true(change.get("after_sensitive"))
        before_state = "unknown" if before_unknown else "known"
        after_state = "unknown until apply" if after_unknown else "known"
        sensitive = before_sensitive or after_sensitive
        actions = change.get("actions", [])
        if before_unknown or after_unknown:
            value_comparison = "value comparison unavailable"
        elif change.get("before") == change.get("after"):
            value_comparison = "prior and proposed values are equal"
        else:
            value_comparison = "prior and proposed values differ"
        action_text = ", ".join(actions) if isinstance(actions, list) else "unknown"

        expression = configured_outputs.get(name, {}).get("expression", {})
        references = expression.get("references", []) if isinstance(expression, dict) else []
        dependencies = sorted(
            {
                address
                for reference in references
                if isinstance(reference, str)
                if (address := _resource_for_reference(reference, set(resource_changes)))
            }
        )
        dependency_actions = [
            (address, actions_by_address.get(address, []))
            for address in dependencies
        ]
        expected_dependencies = [
            address
            for address, actions in dependency_actions
            if address in allowed and actions == ["update"]
        ]
        out_of_scope_dependencies = [
            address
            for address, actions in dependency_actions
            if actions not in ([], ["no-op"], ["read"])
            and (address not in allowed or actions != ["update"])
        ]

        if out_of_scope_dependencies:
            assessment = (
                "CONTRADICTS PRESERVATION: output depends on an out-of-scope "
                "resource action."
            )
        elif expected_dependencies:
            assessment = (
                "EXPECTED PREPARE CONSEQUENCE: output depends on an allowed "
                "prepare resource update."
            )
        else:
            assessment = (
                "UNEXPLAINED BY PREPARE: no allowed changed resource dependency "
                "accounts for this output."
            )

        dependency_text = ", ".join(
            f"{address} ({', '.join(actions) or 'no resource action'})"
            for address, actions in dependency_actions
        ) or "no direct resource dependency found"
        lines.append(
            f"- {name}: prior value {before_state}; proposed value {after_state}; "
            f"output action(s): {action_text}; {value_comparison}; "
            f"{'sensitive value withheld' if sensitive else 'value withheld'}; "
            f"dependencies: {dependency_text}. {assessment}"
        )

    return "\n".join(lines)


def main() -> int:
    if len(sys.argv) != 3 or sys.argv[2] not in {"prepare", "activate"}:
        print(
            "Usage: analyze_private_plan_outputs.py <private-plan-json> <phase>",
            file=sys.stderr,
        )
        return 2
    try:
        plan = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        print("Private Terraform plan review data could not be read.", file=sys.stderr)
        return 1
    if not isinstance(plan, dict):
        print("Private Terraform plan review data is invalid.", file=sys.stderr)
        return 1
    print(summarize_plan(plan, sys.argv[2]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
