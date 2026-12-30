#!/usr/bin/env bash
set -euo pipefail

endpoint="http://127.0.0.1:4566"
region="us-east-1"
scripts_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

for dependency in aws curl jq zip; do
  if ! command -v "$dependency" >/dev/null; then
    echo "Required command is missing: $dependency" >&2
    exit 1
  fi
done

local_aws() {
  env -i PATH="$PATH" AWS_ACCESS_KEY_ID=test AWS_SECRET_ACCESS_KEY=test \
    AWS_CONFIG_FILE=/dev/null AWS_SHARED_CREDENTIALS_FILE=/dev/null \
    AWS_EC2_METADATA_DISABLED=true AWS_MAX_ATTEMPTS=1 \
    aws --endpoint-url "$endpoint" --region "$region" --no-cli-pager \
    --output json --cli-connect-timeout 5 --cli-read-timeout 120 "$@"
}

local_http() {
  curl --noproxy '*' --fail --silent --show-error --max-time 5 "$endpoint$1"
}

local_http /_floci/health | jq -e '.cloud == "aws" and .status == "UP"' >/dev/null

work_dir="$(mktemp -d "${TMPDIR:-/tmp}/gootip-floci-smoke.XXXXXXXX")"
run_id="gootip-floci-smoke-${work_dir##*.}"
sender="$run_id@example.test"
identity_created=false
function_created=false

cleanup() {
  if [[ "$function_created" == true ]]; then
    local_aws lambda delete-function --function-name "$run_id" >/dev/null || true
  fi
  if [[ "$identity_created" == true ]]; then
    local_aws sesv2 delete-email-identity --email-identity "$sender" >/dev/null || true
  fi
  rm -rf -- "$work_dir"
}
trap cleanup EXIT

zip -q -j "$work_dir/function.zip" "$scripts_dir/fixtures/floci_smoke.cjs"
local_aws sesv2 create-email-identity --email-identity "$sender" >/dev/null
identity_created=true

local_aws lambda create-function --function-name "$run_id" \
  --runtime nodejs24.x --handler floci_smoke.handler \
  --role arn:aws:iam::000000000000:role/gootip-floci-smoke \
  --environment "Variables={FLOCI_SMOKE_SENDER=$sender}" \
  --timeout 15 --zip-file "fileb://$work_dir/function.zip" >/dev/null
function_created=true

payload="$(jq -nc --arg runId "$run_id" '{Records: [{body: ({$runId} | tojson)}]}')"
invocation="$(local_aws lambda invoke --function-name "$run_id" \
  --cli-binary-format raw-in-base64-out --payload "$payload" "$work_dir/result.json")"
if ! jq -e '.StatusCode == 200 and (.FunctionError | not)' <<< "$invocation" >/dev/null; then
  echo "Fixture Lambda invocation failed." >&2
  cat "$work_dir/result.json" >&2
  exit 1
fi

message_id="$(jq -er '.messageIds[0] | strings | select(length > 0)' "$work_dir/result.json")"
if ! local_http "/_aws/ses?email=$sender" | jq -e \
  --arg id "$message_id" --arg sender "$sender" --arg subject "Gootip Floci smoke $run_id" \
  'any(.messages[]; .Id == $id and .Source == $sender and .Subject == $subject)' >/dev/null; then
  echo "SES capture did not contain the fixture message for $run_id." >&2
  exit 1
fi

echo "Node.js 24 fixture sent captured SES message $message_id ($run_id)."
