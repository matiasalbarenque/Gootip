"""Verify the actual Terraform mock plan, without invoking AWS or applying it."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from check_release_plan_scope import check_plan


def verify(messages: list[dict]) -> dict:
    # Diagnostics here belong only to the synthetic, credential-free fixture.
    errors = [
        m["diagnostic"]
        for m in messages
        if m.get("type") == "diagnostic" and m["diagnostic"].get("severity") == "error"
    ]
    if errors:
        raise ValueError(
            "Terraform mock diagnostic: "
            + "; ".join(
                f"{e.get('summary', '')}: {e.get('detail', '')}"[:600]
                for e in errors[:3]
            )
        )
    versions = [m.get("terraform") for m in messages if m.get("type") == "version"]
    summaries = [m["test_summary"] for m in messages if m.get("type") == "test_summary"]
    if (
        versions != ["1.17.1"]
        or len(summaries) != 1
        or summaries[0]
        != {
            "status": "pass",
            "passed": 2,
            "failed": 0,
            "errored": 0,
            "skipped": 0,
        }
    ):
        raise ValueError("both mocked recovery runs must pass with Terraform 1.17.1")
    plans = [
        m["test_plan"]
        for m in messages
        if m.get("type") == "test_plan"
        and m.get("@testrun") == "rollback_to_previous_stable"
    ]
    if len(plans) != 1:
        raise ValueError("missing exact mocked rollback plan")
    plan = plans[0]
    check_plan(plan, "activate")
    changes = {
        r["address"]: r["change"]
        for r in plan.get("resource_changes", [])
        if r["change"]["actions"] not in ([], ["no-op"], ["read"])
    }
    expected = {
        f"aws_lambda_alias.gootip_{service}_stable[0]" for service in ("auth", "core")
    }
    if set(changes) != expected:
        raise ValueError("rollback must update exactly the two stable aliases")
    for change in changes.values():
        before, after = change["before"], change["after"]
        fields = {
            k for k in before.keys() | after.keys() if before.get(k) != after.get(k)
        }
        if (
            fields != {"function_version"}
            or before["function_version"] != "5"
            or after["function_version"] != "1"
            or change.get("after_unknown")
        ):
            raise ValueError("rollback must change only known stable version 5 to 1")
    return {
        "record_type": "mocked_alias_rollback",
        "terraform_version": "1.17.1",
        "mocked_runs_passed": 2,
        "resource_actions": {"create": 0, "update": 2, "delete": 0, "replace": 0},
        "auth": {"before": "5", "after": "1"},
        "core": {"before": "5", "after": "1"},
        "only_stable_target_versions_changed": True,
        "aws_mutated": False,
        "live_rollback_exercised": False,
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--test-output", type=Path, required=True)
    parser.add_argument("--report", type=Path, required=True)
    args = parser.parse_args()
    try:
        report = verify(
            [
                json.loads(line)
                for line in args.test_output.read_text().splitlines()
                if line.strip()
            ]
        )
        args.report.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n")
    except (OSError, ValueError, KeyError, TypeError) as error:
        print(f"Mocked rollback rejected: {error}", file=sys.stderr)
        return 1
    print(
        "Mocked rollback verified: 0 creates, 2 stable-target updates, 0 deletes or replacements; all other resources unchanged."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
