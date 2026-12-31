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
    --output json --cli-connect-timeout 5 --cli-read-timeout 10 "$@"
}

local_http() {
  curl --noproxy '*' --fail --silent --show-error --max-time 5 "$endpoint$1"
}

create_queue() {
  # Floci advertises its Docker DNS name. Host requests use the loopback URL.
  local_aws sqs create-queue "$@" | jq -er --arg endpoint "$endpoint" \
    '.QueueUrl | capture("^http://[^/]+(?<path>/[^?#]+)$") | $endpoint + .path'
}

wait_for() {
  local description="$1"
  shift
  local deadline=$((SECONDS + 90))
  until "$@"; do
    if ((SECONDS >= deadline)); then
      echo "Timed out waiting for $description ($run_id)." >&2
      return 1
    fi
    sleep 1
  done
}

local_http /_floci/health | jq -e '.cloud == "aws" and .status == "UP"' >/dev/null

work_dir="$(mktemp -d "${TMPDIR:-/tmp}/gootip-floci-smoke.XXXXXXXX")"
run_id="gootip-floci-smoke-${work_dir##*.}"
sender="$run_id@example.test"
identity_created=false
function_created=false
mapping_id=""
source_url=""
dlq_url=""
feedback_url=""
topic_arn=""
configuration_set_created=false

cleanup() {
  if [[ "$configuration_set_created" == true ]]; then
    local_aws sesv2 delete-configuration-set --configuration-set-name "$run_id" >/dev/null || true
  fi
  if [[ -n "$topic_arn" ]]; then
    local_aws sns delete-topic --topic-arn "$topic_arn" >/dev/null || true
  fi
  if [[ -n "$feedback_url" ]]; then
    local_aws sqs delete-queue --queue-url "$feedback_url" || true
  fi
  if [[ -n "$mapping_id" ]]; then
    local_aws lambda delete-event-source-mapping --uuid "$mapping_id" >/dev/null || true
  fi
  if [[ "$function_created" == true ]]; then
    local_aws lambda delete-function --function-name "$run_id" >/dev/null || true
  fi
  if [[ -n "$source_url" ]]; then
    local_aws sqs delete-queue --queue-url "$source_url" || true
  fi
  if [[ -n "$dlq_url" ]]; then
    local_aws sqs delete-queue --queue-url "$dlq_url" || true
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
  --timeout 10 --zip-file "fileb://$work_dir/function.zip" >/dev/null
function_created=true

receive_limit=2
dlq_url="$(create_queue --queue-name "$run_id-dlq")"
dlq_arn="$(local_aws sqs get-queue-attributes --queue-url "$dlq_url" \
  --attribute-names QueueArn | jq -er '.Attributes.QueueArn')"
source_attributes="$(jq -nc --arg arn "$dlq_arn" --argjson limit "$receive_limit" \
  '{VisibilityTimeout: "10", RedrivePolicy: ({deadLetterTargetArn: $arn, maxReceiveCount: $limit} | tojson)}')"
source_url="$(create_queue --queue-name "$run_id-jobs" --attributes "$source_attributes")"
source_arn="$(local_aws sqs get-queue-attributes --queue-url "$source_url" \
  --attribute-names QueueArn | jq -er '.Attributes.QueueArn')"
mapping_id="$(local_aws lambda create-event-source-mapping --function-name "$run_id" \
  --event-source-arn "$source_arn" --batch-size 1 | jq -er '.UUID')"

captured_email() {
  local_http "/_aws/ses?email=$sender" | jq -er \
    --arg sender "$sender" --arg run "$run_id" '
      first(.messages[] | select(
        .Source == $sender and
        .Subject == "Gootip Floci smoke \($run)" and
        .Body.text_part == "Synthetic message for \($run)" and
        .Destination.ToAddresses == ["recipient@example.test"]
      ) | .Id | strings | select(length > 0))'
}

dead_letter_received() {
  local_aws sqs receive-message --queue-url "$dlq_url" --wait-time-seconds 2 | jq -e \
    --arg body "$failure_body" 'any(.Messages[]?; .Body == $body)' >/dev/null
}

failed_at_receive_limit() {
  local_aws logs filter-log-events --log-group-name "/aws/lambda/$run_id" | jq -e \
    --arg run "$run_id" --argjson limit "$receive_limit" '
      [.events[].message | capture("Fixture (?<run>[^ ]+) failed at receive (?<count>[0-9]+)") |
        select(.run == $run) | .count | tonumber] | sort == [range(1; $limit + 1)]' >/dev/null
}

success_body="$(jq -nc --arg runId "$run_id" '{$runId}')"
local_aws sqs send-message --queue-url "$source_url" --message-body "$success_body" >/dev/null
message_id="$(wait_for 'SES to capture the SQS-triggered email' captured_email)"
echo "SQS invoked the Node.js 24 fixture and SES captured $message_id ($run_id)."

failure_body="$(jq -nc --arg runId "$run_id" '{$runId, fail: true}')"
local_aws sqs send-message --queue-url "$source_url" --message-body "$failure_body" >/dev/null
wait_for 'the failed SQS message to reach the DLQ' dead_letter_received
wait_for "Lambda logs showing $receive_limit failed receives" failed_at_receive_limit
echo "SQS moved the fixture message to the DLQ after $receive_limit failed receives ($run_id)."

topic_arn="$(local_aws sns create-topic --name "$run_id-feedback" | jq -er '.TopicArn')"
feedback_url="$(create_queue --queue-name "$run_id-feedback")"
feedback_arn="$(local_aws sqs get-queue-attributes --queue-url "$feedback_url" \
  --attribute-names QueueArn | jq -er '.Attributes.QueueArn')"
feedback_attributes="$(jq -nc --arg queue "$feedback_arn" --arg topic "$topic_arn" '
  {Policy: ({Version: "2012-10-17", Statement: [{
    Effect: "Allow", Principal: {Service: "sns.amazonaws.com"}, Action: "sqs:SendMessage",
    Resource: $queue, Condition: {ArnEquals: {"aws:SourceArn": $topic}}
  }]} | tojson)}')"
local_aws sqs set-queue-attributes --queue-url "$feedback_url" --attributes "$feedback_attributes"
local_aws sns subscribe --topic-arn "$topic_arn" --protocol sqs \
  --notification-endpoint "$feedback_arn" >/dev/null

local_aws sesv2 create-configuration-set --configuration-set-name "$run_id" >/dev/null
configuration_set_created=true
event_destination="$(jq -nc --arg topic "$topic_arn" '{
  Enabled: true, MatchingEventTypes: ["DELIVERY", "BOUNCE", "COMPLAINT"],
  SnsDestination: {TopicArn: $topic}
}')"
local_aws sesv2 create-configuration-set-event-destination --configuration-set-name "$run_id" \
  --event-destination-name feedback --event-destination "$event_destination" >/dev/null

send_simulator_email() {
  local scenario="$1"
  local destination content
  destination="$(jq -nc --arg address "$scenario@simulator.amazonses.com" '{ToAddresses: [$address]}')"
  content="$(jq -nc --arg subject "Gootip Floci smoke $run_id $scenario" '{
    Simple: {Subject: {Data: $subject}, Body: {Text: {Data: "Synthetic feedback test"}}}
  }')"
  local_aws sesv2 send-email --from-email-address "$sender" --destination "$destination" \
    --content "$content" --configuration-set-name "$run_id" | jq -er '.MessageId'
}

feedback_received() {
  # Peek so separate polls can see all the messages even if they arrive at different times.
  local_http "/_aws/sqs/messages?QueueUrl=$feedback_url" | jq -e \
    --arg topic "$topic_arn" --arg delivery "$delivery_id" --arg bounce "$bounce_id" \
    --arg complaint "$complaint_id" '
      [.messages[].Body | fromjson | select(.Type == "Notification" and .TopicArn == $topic) |
        .Message | fromjson] as $events |
      any($events[]; .mail.messageId == $delivery and .eventType == "Delivery" and .delivery != null) and
      any($events[]; .mail.messageId == $bounce and .eventType == "Bounce" and .bounce.bounceType == "Permanent") and
      any($events[]; .mail.messageId == $complaint and .eventType == "Complaint" and .complaint != null) and
      any($events[]; .mail.messageId == $complaint and .eventType == "Delivery" and .delivery != null)
    ' >/dev/null
}

delivery_id="$(send_simulator_email success)"
bounce_id="$(send_simulator_email bounce)"
complaint_id="$(send_simulator_email complaint)"
wait_for 'the SES simulator events to reach the SNS feedback queue' feedback_received
echo "SQS received SNS-wrapped SES delivery, permanent bounce, and complaint events ($run_id)."
echo "Floci also published a delivery event for the complaint simulator message."
