# SPEC 06 — CMS OTP email delivery with Lambda and SES

> **Status:** Draft
> **Depends on:** [CMS SPEC 05](05-cms-email-otp.md), [Email Templates SPEC 01](../../gootip-email-templates/specs/01-transactional-email-templates.md), and [Infra SPEC 11](../../gootip-infra/specs/11-cicd-aws-deployment.md).
> **Date:** 2026-12-30
> **Objective:** Deliver queued CMS verification codes through a dedicated AWS Lambda and Amazon SES.

Keep the OTP delivery handler and its tests in `gootip-auth`. The worker consumes the stored SES template published by Email Templates SPEC 01. Manage worker infrastructure and release integration in `gootip-infra` and the existing GitHub Actions workflows.

## Scope

**In**

- Add a dedicated Lambda named `gootip-auth-otp-email-${var.env}` with a native TypeScript SQS handler on Node.js 24. Its AWS dev name is `gootip-auth-otp-email-dev`. Reuse the existing pnpm, TypeScript, Vitest, artifact packaging, and Terraform conventions. Add one independently deployable worker artifact.
- Send through SES v2 `SendEmail` using the stored `cms-sign-in-code` template and its `otp` variable. Keep the sender configurable and verified. Document Easy DKIM and sandbox constraints. Disable engagement tracking for these emails.
- Process SQS redeliveries, partial batch failures, and expiration. Record SES acceptance separately from confirmed delivery. Activate OTP for the AWS dev pilot after verified staff test accounts can complete the full flow.

**Out of scope**

- SES delivery, bounce, and complaint event processing, which belongs to [CMS SPEC 07](07-ses-delivery-feedback.md).
- Template authoring, build, preview, and publication, which belong to Email Templates SPEC 01.
- Future Auth notices for MFA or passkey enrollment. If they need dedicated handlers, place them under `gootip-auth/src/emails-delivery/mfa/` and `gootip-auth/src/emails-delivery/passkey/`.
- Public release and production SES access.

## Data model

| State             | Contract                                                                                                                                                                                              |
| ----------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Queue event       | Consume `CmsOtpEmailRequestedV1` from SPEC 05. Resolve the opaque job ID through the existing Auth PostgreSQL deployment.                                                                             |
| Delivery record   | Reuse `auth.emailOtpDelivery` from SPEC 05. Maintain processing state, expiry, and the SES message ID when returned. Atomically claim work and discard the delivery payload when the job is terminal. |
| SES configuration | Configure the sender, region, stored template name, and an optional configuration-set name. SPEC 07 supplies the configuration set.                                                                   |
| Send data         | The worker reads the recipient and current code from the server-side delivery record. SES renders the stored template using `TemplateData.otp` as a six-digit string.                                 |

## Producer handoff and dev activation

The SPEC 05 producer sends the following message to the standard queue. The
DLQ carries the same contract.

```json
{
  "version": 1,
  "type": "cms-otp-email-requested",
  "jobId": "00000000-0000-4000-8000-000000000000"
}
```

Auth stores the recipient, encrypted code, and expiry in
`auth.emailOtpDelivery`. A retry of the same publication reuses `jobId`. The
consumer must handle duplicate references and tolerate receiving a reference
before Auth records the SQS acknowledgment. The worker handoff must resolve
delivery decryption through a scoped key before rollout. The current producer
encrypts delivery records with Auth's secret configuration.

Keep `AUTH_CMS_OTP_REQUIRED` and `CORE_CMS_OTP_REQUIRED` disabled in AWS dev
until the SPEC 05 producer check passes, the regional template and sender are
ready, and verified `admin` and `editor` pilot accounts can receive and use a
code through the deployed worker. Record SQS publication, SES acceptance, and
inbox receipt separately. Rehearse the assisted recovery procedure with a test
account before the pilot cutover.
[Producer check](../../gootip-infra/README.md#aws-dev-cms-otp-producer-check) ·
[Assisted recovery](../../gootip-auth/README.md#recover-staff-access-after-loss-of-an-inbox)

## Implementation plan

1. Add `gootip-auth/src/emails-delivery/otp/lambda.ts` as the worker entry point. Export a typed SQS `handler` that processes records and returns partial batch failures. Bundle it as `dist/otp-email-lambda.mjs`, package it in `otp-email-lambda.zip`, and configure the AWS handler as `dist/otp-email-lambda.handler`. Pin the AWS SDK dependency and extend release verification to cover the worker. Use the stored template contract from Email Templates SPEC 01 when building the SES request.
2. Implement atomic job claiming against Auth's delivery records. Check immediately before sending that the job is current and its challenge is pending and unexpired. Acknowledge stale jobs. On a known transient failure, release the job for retry within its remaining lifetime. Stop retrying terminal failures. Record ambiguous SES outcomes for diagnosis and leave recovery to an explicit resend. The worker must not generate new codes.
3. Connect the standard SQS queue to the worker using an event source mapping with partial batch reporting. Start with a small batch and a zero-second batching window. Set the visibility timeout using AWS guidance. Set the worker timeout and receive limit so useful retries fit within the OTP lifetime. Make expiry a separate hard check. Validate throughput against the SES sandbox send rate.
4. In `gootip-infra`, configure the SES sender identity in the dev region and complete its verification before sending. Give the worker queue consumption and SES send permissions scoped to the designated queue and verified identity. Place the worker on the private network so it can access Auth PostgreSQL and SES through private HTTPS. Give it a dedicated database role limited to the delivery state and a narrow challenge validity lookup. Grant access to the delivery encryption key independently of Auth's signing secrets.
5. In the [local Floci environment](../../gootip-infra/README.md#local-floci-spec-18), load the template through the Email Templates SPEC 01 setup and invoke the packaged worker through SQS using the local SES endpoint and test credentials. Use synthetic delivery records in an isolated local database. Verify the rendered text and HTML and correlate the captured message with the SES message ID. Exercise retry and DLQ behavior with synthetic jobs.
6. Before activating the worker in AWS dev, confirm that the template has been published and validated in the worker's region according to Email Templates SPEC 01. Verify SQS concurrency, scoped IAM, and private PostgreSQL and SES connectivity. Confirm actual receipt in a verified inbox, then enable the dev pilot and verify the role and session cutover from SPEC 05. Record redacted delivery evidence, queue age and DLQ checks, and the recovery procedure.

## Acceptance criteria

- [ ] A synthetic Auth job published to Floci invokes the packaged Node.js 24 worker through SQS. SES v2 captures the rendered email locally and the recorded SES message ID matches the captured message.
- [ ] A job published by Auth reaches the dedicated worker, SES accepts the request, and the code arrives in a verified dev inbox. The code completes the CMS sign-in for the pilot accounts.
- [ ] The HTML and text variants render the same instructions. The subject, SQS payload, DLQ payload, and diagnostic logs contain no code.
- [ ] The worker sends using the stored template contract from Email Templates SPEC 01. Its ZIP contains only the sender code and its runtime dependencies.
- [ ] A duplicate of a completed job and an expired, consumed, or superseded job cause no new SES call. Parallel invocations cannot both claim the same pending job. The tests cover an ambiguous SES response and demonstrate the documented resend behavior.
- [ ] A transient failure retries only the failed record in a mixed batch. Unprocessable events reach the DLQ and can be diagnosed from job metadata. Manual redrive cannot send an expired code.
- [ ] The worker uses a dedicated execution role, limited database access, and a verified sender. Auth's producer retains its own queue-only mail permission.
- [ ] Auth, worker packaging, and Terraform checks pass. Dev verification distinguishes queue acceptance, SES acceptance, and actual receipt.

## Decisions

- Use a native Node.js 24 TypeScript handler. The worker consumes SQS events, so an HTTP routing framework adds no functionality here.
- Reference the template published by Email Templates SPEC 01 by name. Auth owns recipient selection, dynamic data, job routing, and delivery policy for the OTP.
- Keep OTP material in Auth's delivery records so the queue and DLQ only carry opaque references. This requires private connectivity from the worker to PostgreSQL and SES.

## Risks

| Risk                                                     | Mitigation                                                                                                                                  |
| -------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------- |
| SES accepts an email while the worker loses its response | Keep ambiguous outcomes observable and require explicit resend. SQS partial batch reporting does not guarantee exactly-once email delivery. |
| A backlog outlives codes                                 | Monitor queue age, limit retries to the actual expiry, and tell the user when they can request a fresh code.                                |
| Private networking adds recurring cost                   | Confirm subnet availability and endpoint cost in the reviewed dev plan.                                                                     |

## References

- [AWS Lambda TypeScript handlers](https://docs.aws.amazon.com/lambda/latest/dg/lambda-typescript.html)
- [AWS Lambda SQS configuration](https://docs.aws.amazon.com/lambda/latest/dg/services-sqs-configure.html)
- [Amazon SES sender identities](https://docs.aws.amazon.com/ses/latest/dg/creating-identities.html)
- [Amazon SES v2 stored templates](https://docs.aws.amazon.com/ses/latest/dg/send-personalized-email-api.html)
- [Private connectivity to Amazon SES](https://docs.aws.amazon.com/ses/latest/dg/send-email-set-up-vpc-endpoints.html)
