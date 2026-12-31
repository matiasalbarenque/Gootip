# SPEC 07 — SES delivery feedback and sender reputation

> **Status:** Draft
> **Depends on:** [CMS SPEC 06](06-cms-otp-email-delivery.md) and [Infra SPEC 06](../../gootip-infra/specs/06-dev-observability-and-credit-controls.md).
> **Date:** 2026-12-30
> **Objective:** Process SES delivery, bounce, and complaint events so Gootip can diagnose OTP delivery failures and manage sender reputation.

Manage SES, SNS, SQS, and monitoring in `gootip-infra`. Keep the feedback handler and its tests in `gootip-auth`, alongside the sender from SPEC 06.

## Scope

**In**

- Publish `Delivery`, `Bounce`, and `Complaint` from the SES configuration set to a scoped SNS topic. Subscribe a dedicated SQS queue with its own DLQ and process it with a small Lambda.
- Distinguish confirmed delivery to the recipient mail server, temporary bounce, permanent bounce, and complaint. Use SES suppression settings for permanent bounces and complaints. Route affected staff through the existing assisted recovery procedure when their address needs to change.
- Add sanitized diagnostics and alerts for complaint or permanent bounce activity and feedback processing failures. Test SES publication using its mailbox simulator.

**Out of scope**

- Changes to the OTP policy, account roles, or session state in response to a mail event.
- Marketing mail, engagement tracking, automatic resending, and production SES activation.

## Data model

| State                     | Contract                                                                                                                                                                                                                |
| ------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| SES feedback notification | Parse the SNS envelope and validate the event fields required by the handler. Use the SES message ID and the event type to correlate with SPEC 06.                                                                      |
| Operational record        | Keep event type, bounce category when applicable, SES message ID, and timestamp. Use the SES message ID and event type to group repeated notifications during triage. Avoid logging the raw event or recipient address. |
| Suppression state         | Use SES-managed suppression for `BOUNCE` and `COMPLAINT`. Keep any review or address correction in the operator procedure.                                                                                              |

## Implementation plan

1. Add the SES configuration set and SNS event destination. Configure the sender from SPEC 06 to use the set and restrict the topic policy to the expected SES source. Verify the dev suppression configuration.
2. Add a dedicated SQS subscription, DLQ, and Lambda trigger. Scope the queue policy to the expected SNS topic and the worker role to its feedback queue and logging. Keep this flow independent of the send queue.
3. Implement the TypeScript handler to classify known event types and produce sanitized operational records. Handle temporary bounces as delivery diagnostics. Surface permanent bounces and complaints for review. Use SES-native reputation signals for aggregate rates and alert on feedback worker failures and DLQ activity.
4. Run local end-to-end tests in the [Floci environment](../../gootip-infra/README.md#local-floci-spec-18). Send to the SES mailbox simulator and exercise the handler with the SNS envelopes delivered to SQS. Confirm that a delivery and complaint with the same SES message ID remain distinct and that a replay of either event is safe. Use a separate synthetic transient bounce fixture to test that classification.
5. Document triage by SES message ID, mail-server delivery semantics, suppression review, and assisted address recovery. Exercise successful delivery, bounce, and complaint with the SES mailbox simulator in AWS dev. Verify suppression settings separately because simulator traffic does not reproduce account suppression or reputation changes.

## Acceptance criteria

- [ ] A test sent with the CMS configuration set generates the expected SNS and SQS events for successful delivery, permanent bounce, and complaint in Floci and AWS dev. The feedback handler classifies each event and can correlate it to the send attempt.
- [ ] An event replay is safe. It cannot send an email, change an account, or revoke a session. Repeated events can be identified by SES message ID and event type.
- [ ] Permanent bounces and complaints are visible for review. SES suppression is configured for both reasons. Temporary bounces do not create application-level suppression entries.
- [ ] A malformed or repeatedly failing message reaches the feedback DLQ and the operator can see the alarm. Feedback failure does not interrupt OTP issuance or sending.
- [ ] Logs and exported evidence omit OTPs, message bodies, and recipient addresses. The Auth and Terraform checks pass and the dev runbook records the simulator evidence.

## Decisions

- Keep feedback off the login and email delivery paths. A feedback outage affects observability while sending can continue.
- Use SES-managed suppression and an operator recovery procedure. Account access decisions remain with Auth.
- Reuse a native TypeScript Lambda handler for the feedback queue. Keep its IAM role and failure handling independent from the email delivery worker.

## Risks

| Risk                                                             | Mitigation                                                                                                                          |
| ---------------------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------- |
| Raw feedback exposes recipient information                       | Scope access to the SNS topic, queues, and DLQ. Use sanitized logs and bounded queue and diagnostic retention.                      |
| An address is suppressed while still assigned to a staff account | Confirm the event, resolve the destination through approved admin access, and follow assisted recovery to verify a working address. |

## References

- [SES configuration sets and SNS notifications](https://docs.aws.amazon.com/ses/latest/dg/configure-sns-notifications.html)
- [SES account-level suppression](https://docs.aws.amazon.com/ses/latest/dg/sending-email-suppression-list.html)
- [SES mailbox simulator](https://docs.aws.amazon.com/ses/latest/dg/send-an-email-from-console.html)
