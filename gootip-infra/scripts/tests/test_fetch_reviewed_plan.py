from __future__ import annotations

import hashlib
import json
import sys
import tempfile
import unittest
from argparse import Namespace
from copy import deepcopy
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SCRIPTS))

import fetch_reviewed_plan as fetch


class ReviewedPlanSupplementTests(unittest.TestCase):
    def test_supplement_binds_exact_plan_json_record_and_state(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            plan = root / "plan.tfplan"
            plan.write_bytes(b"saved plan")
            plan_json = root / "plan.json"
            plan_json.write_text('{"resource_changes":[]}')
            record_path = root / "plan-record.json"
            record_path.write_text("{}")
            record = {
                "plan_object_key": "plans/p/1/prepare/terraform.tfplan",
                "plan_object_version": "plan-version",
                "plan_json_object_key": "plans/p/1/prepare/terraform-plan.json",
                "plan_json_object_version": "json-version",
                "plan_sha256": hashlib.sha256(plan.read_bytes()).hexdigest(),
            }
            args = Namespace(
                plan_key=record["plan_object_key"],
                plan_version_id=record["plan_object_version"],
                plan_json_key=record["plan_json_object_key"],
                plan_json_version_id=record["plan_json_object_version"],
                record_key="plans/p/1/prepare/plan-record.json",
                record_version_id="record-version",
                state_object_version="state-version",
                state_lineage="lineage-id",
                state_serial=17,
            )
            supplement = {
                "plan": {
                    "key": args.plan_key,
                    "version_id": args.plan_version_id,
                    "sha256": hashlib.sha256(plan.read_bytes()).hexdigest(),
                },
                "plan_json": {
                    "key": args.plan_json_key,
                    "version_id": args.plan_json_version_id,
                    "sha256": hashlib.sha256(plan_json.read_bytes()).hexdigest(),
                },
                "plan_record": {
                    "key": args.record_key,
                    "version_id": args.record_version_id,
                    "sha256": hashlib.sha256(record_path.read_bytes()).hexdigest(),
                },
                "state": {
                    "bucket": "gootip-terraform-state-254234664925",
                    "key": "gootip/dev/terraform.tfstate",
                    "version_id": args.state_object_version,
                    "lineage": args.state_lineage,
                    "serial": args.state_serial,
                    "sha256": "f" * 64,
                },
            }

            fetch.verify_supplemental_review(
                supplement, record, record_path, plan, plan_json, args
            )

            supplement["plan_json"]["sha256"] = "0" * 64
            with self.assertRaisesRegex(ValueError, "approved artifacts"):
                fetch.verify_supplemental_review(
                    supplement, record, record_path, plan, plan_json, args
                )

    def test_current_state_must_match_supplement(self):
        with tempfile.TemporaryDirectory() as directory:
            state_file = Path(directory) / "state.json"
            state_file.write_text(json.dumps({"lineage": "lineage-id", "serial": 17}))
            supplement = {
                "state": {
                    "version_id": "state-version",
                    "lineage": "lineage-id",
                    "serial": 17,
                    "sha256": hashlib.sha256(state_file.read_bytes()).hexdigest(),
                }
            }
            s3_state_file = Path(directory) / "s3-state.json"
            s3_state_file.write_bytes(state_file.read_bytes())
            fetch.verify_current_state(
                {}, supplement, state_file, s3_state_file, "state-version"
            )
            with self.assertRaisesRegex(ValueError, "state changed"):
                fetch.verify_current_state(
                    {}, supplement, state_file, s3_state_file, "new-state-version"
                )

    def test_current_state_can_be_verified_against_plan_record_without_supplement(self):
        with tempfile.TemporaryDirectory() as directory:
            state = {"lineage": "lineage-id", "serial": 17, "resources": []}
            state_file = Path(directory) / "state.json"
            state_file.write_text(json.dumps(state))
            s3_state_file = Path(directory) / "s3-state.json"
            s3_state_file.write_text(json.dumps(state))
            record = {
                "state_lineage": "lineage-id",
                "state_serial": 17,
                "state_object_version": "state-version",
            }
            args = Namespace(
                record=Path(directory) / "plan-record.json",
                supplement=None,
                state_file=state_file,
                s3_state_file=s3_state_file,
                state_object_version="state-version",
                expected_state_lineage="lineage-id",
                expected_state_serial=17,
            )
            args.record.write_text(json.dumps(record))
            fetch.verify_state(args)
            args.state_object_version = "changed-version"
            with self.assertRaisesRegex(ValueError, "state changed"):
                fetch.verify_state(args)

    def test_state_pull_check_order_does_not_hide_content_or_identity_changes(self):
        state = {
            "lineage": "lineage-id",
            "serial": 17,
            "resources": [{"type": "aws_lambda_alias", "name": "stable"}],
            "outputs": {"api_url": {"value": "https://example.test"}},
            "check_results": [
                {
                    "object_kind": "var",
                    "config_addr": f"var.{name}",
                    "status": "pass",
                    "objects": [{"object_addr": f"var.{name}", "status": "pass"}],
                }
                for name in ("aws_account_id", "aws_region")
            ],
        }
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            args = Namespace(
                record=root / "plan-record.json",
                supplement=None,
                state_file=root / "pulled-state.json",
                s3_state_file=root / "s3-state.json",
                state_object_version="state-version",
                expected_state_lineage="lineage-id",
                expected_state_serial=17,
            )
            args.record.write_text(
                json.dumps(
                    {
                        "state_lineage": "lineage-id",
                        "state_serial": 17,
                        "state_object_version": "state-version",
                    }
                )
            )
            args.s3_state_file.write_text(json.dumps(state))
            pulled = deepcopy(state)
            pulled["check_results"].reverse()
            args.state_file.write_text(json.dumps(pulled))
            fetch.verify_state(args)

            cases = {
                "resource": {"resources": []},
                "output": {"outputs": {}},
                "lineage": {"lineage": "other-lineage"},
                "serial": {"serial": 18},
                "missing check": {"check_results": pulled["check_results"][:1]},
                "duplicate check": {"check_results": pulled["check_results"] * 2},
                "failed check": {
                    "check_results": [
                        {**pulled["check_results"][0], "status": "fail"},
                        pulled["check_results"][1],
                    ]
                },
                "failed check object": {
                    "check_results": [
                        {
                            **pulled["check_results"][0],
                            "objects": [
                                {"object_addr": "var.aws_region", "status": "fail"}
                            ],
                        },
                        pulled["check_results"][1],
                    ]
                },
            }
            for name, change in cases.items():
                with self.subTest(name=name):
                    args.state_file.write_text(json.dumps({**pulled, **change}))
                    with self.assertRaisesRegex(ValueError, "state changed"):
                        fetch.verify_state(args)


if __name__ == "__main__":
    unittest.main()
