#!/usr/bin/env bash
set -euo pipefail

infra_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "$infra_root"

: "${TF_VAR_aws_account_id:?Run under direnv with the dev non-secret inputs loaded.}"
: "${TF_VAR_app_secret_arn:?Missing the existing application secret ARN.}"
: "${TF_VAR_db_master_secret_arn:?Missing the existing RDS master secret ARN.}"

unset AWS_ACCESS_KEY_ID AWS_SECRET_ACCESS_KEY AWS_SESSION_TOKEN AWS_SECURITY_TOKEN
unset TF_CLI_ARGS_plan

export AWS_PROFILE=gootip-bootstrap-admin
export AWS_REGION=us-east-2
export TF_VAR_eligibility_gate_passed=true
export TF_VAR_account_resource_phase_enabled=true
export TF_VAR_foundation_policy_expansion_enabled=true
export TF_VAR_secrets_manager_kms_key_arn="arn:aws:kms:us-east-2:${TF_VAR_aws_account_id}:key/8c60649d-fef0-41fb-bf95-3940f03ae67b"
export TF_VAR_application_secret_arn="$TF_VAR_app_secret_arn"
export TF_VAR_rds_master_secret_arn="$TF_VAR_db_master_secret_arn"
export TF_VAR_api_gateway_id=nzdgsp46z3
export TF_VAR_api_gateway_core_permissions_enabled=true
export TF_VAR_secretsmanager_vpc_endpoint_id=vpce-006dfbcde9a89457f
export TF_VAR_core_migrations_log_access_enabled=true
export TF_VAR_active_pointer_promotion_enabled=false

plan="artifacts/plans/spec-11-active-pointer-read-iam-$(date -u +%Y%m%dT%H%M%SZ).tfplan"
if terraform -chdir=bootstrap plan \
  -input=false \
  -no-color \
  -detailed-exitcode \
  -out="$plan"; then
  result=0
else
  result=$?
fi

if [[ "${result:-0}" -gt 2 ]]; then
  exit "$result"
fi

if ! python3 - "$infra_root/bootstrap/$plan" "$TF_VAR_aws_account_id" <<'PY'
import json
import sys
from pathlib import Path
import subprocess

plan_path = Path(sys.argv[1])
account_id = sys.argv[2]
plan = json.loads(
    subprocess.run(
        [
            "terraform",
            "-chdir=bootstrap",
            "show",
            "-json",
            str(plan_path.relative_to(Path.cwd() / "bootstrap")),
        ],
        check=True,
        capture_output=True,
        text=True,
    ).stdout
)
changes = [
    resource
    for resource in plan.get("resource_changes", [])
    if resource.get("change", {}).get("actions") not in ([], ["no-op"], ["read"])
]
assert len(changes) == 1, "unexpected resources or actions in bootstrap plan"
resource = changes[0]
change = resource["change"]
assert resource["address"] == 'aws_iam_policy.cicd["deployment"]'
assert change["actions"] == ["update"]
assert {
    key
    for key in set(change["before"]) | set(change["after"])
    if change["before"].get(key) != change["after"].get(key)
} == {"policy"}, "the IAM policy update changes fields other than policy"
assert not [
    name
    for name, output in plan.get("output_changes", {}).items()
    if output.get("actions") not in ([], ["no-op"])
], "unexpected output changes"
assert change["after"]["name"] == "gootip-ci-deployment"

before = json.loads(change["before"]["policy"])
after = json.loads(change["after"]["policy"])
before_statements = {statement["Sid"]: statement for statement in before["Statement"]}
after_statements = {statement["Sid"]: statement for statement in after["Statement"]}
assert set(after_statements) == set(before_statements) | {
    "ListExactActiveReleaseRecord"
}, "unexpected IAM statement changes"
assert all(
    before_statements[sid] == after_statements[sid]
    for sid in before_statements
), "existing deployment permissions changed"
assert after_statements["ListExactActiveReleaseRecord"] == {
    "Sid": "ListExactActiveReleaseRecord",
    "Effect": "Allow",
    "Action": "s3:ListBucket",
    "Resource": f"arn:aws:s3:::gootip-deployment-artifacts-{account_id}",
    "Condition": {
        "StringEquals": {"s3:prefix": "releases/dev/active.json"}
    },
}
assert "PromoteVerifiedActiveReleasePointer" not in after_statements
assert not any(
    statement.get("Action") == "s3:PutObject"
    and statement.get("Resource")
    == f"arn:aws:s3:::gootip-deployment-artifacts-{account_id}/releases/dev/active.json"
    for statement in after_statements.values()
), "plan unexpectedly enables active-pointer promotion"
assert len(json.dumps(after, separators=(",", ":"))) < 5500, "policy exceeds repository size budget"
planned = json.loads(
    subprocess.run(
        [
            "terraform", "-chdir=bootstrap", "show", "-json",
            str(plan_path.relative_to(Path.cwd() / "bootstrap")),
        ],
        check=True, capture_output=True, text=True,
    ).stdout
)
resources = planned.get("planned_values", {}).get("root_module", {}).get("resources", [])
publisher_policy = next(
    item["values"]["policy"]
    for item in resources
    if item["address"] == 'aws_iam_policy.cicd["publishing"]'
)
publisher_statements = json.loads(publisher_policy)["Statement"]
assert not any(
    statement.get("Action") == "s3:PutObject"
    and statement.get("Resource")
    == f"arn:aws:s3:::gootip-deployment-artifacts-{account_id}/releases/dev/active.json"
    for statement in publisher_statements
), "publisher unexpectedly received active-pointer PutObject"
print("Verified IAM policy diff:")
print("+ " + json.dumps(after_statements["ListExactActiveReleaseRecord"], sort_keys=True))
print("- none; existing statements are unchanged")
print("Active-pointer promotion remains disabled; no PutObject grant is planned.")
PY
then
  rejected="artifacts/plans/REJECTED-scope-$(basename "$plan")"
  mv "bootstrap/$plan" "bootstrap/$rejected"
  echo "Plan rejected for unexpected scope and preserved as bootstrap/$rejected." >&2
  exit 1
fi

echo "Approved-scope candidate: bootstrap/$plan"
shasum -a 256 "bootstrap/$plan"
