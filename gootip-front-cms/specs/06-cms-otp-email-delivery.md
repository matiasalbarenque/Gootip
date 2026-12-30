# SPEC 06 — CMS OTP email delivery with Lambda and SES

> **Status:** Draft
> **Depends on:** [CMS SPEC 05](05-cms-email-otp.md) and [Infra SPEC 11](../../gootip-infra/specs/11-cicd-aws-deployment.md).
> **Date:** 2026-12-30
> **Objective:** Deliver queued CMS verification codes through a dedicated AWS Lambda and Amazon SES.

The delivery worker belongs to Auth. Keep the handler, templates, and tests in `gootip-auth`. Manage AWS resources and the release integration in `gootip-infra` and the existing workflows. The CMS receives the enqueue result from SPEC 05.

## Scope

**In**

- Add a dedicated Lambda with a native TypeScript SQS handler on Node.js 24. Reuse the existing pnpm, TypeScript, Vitest, artifact packaging, and Terraform conventions. Add one independently deployable worker artifact.
- Render one English transactional template named `cms-sign-in-code` with plain text and HTML versions. Use the subject `Your Gootip sign-in code`. Include the code, its five-minute lifetime, and a brief instruction to ignore the email if the recipient did not initiate sign-in. Keep the code out of the subject and disable engagement tracking for these emails.
- Send via SES v2 `SendEmail` with a verified, configurable sender in the dev region. Start with a verified mailbox if the domain is pending. Document Easy DKIM verification for a domain identity and the sandbox constraints.
- Process SQS redeliveries, partial batch failures, and expiration. Record SES acceptance separately from confirmed delivery. Activate OTP for the AWS dev pilot after verified staff test accounts can complete the full flow.

**Out of scope**

- SES delivery, bounce, and complaint event processing, which belongs to [CMS SPEC 07](07-ses-delivery-feedback.md).
- Public release, production SES access, and additional email templates.

## Data model

| State             | Contract                                                                                                                                                                                              |
| ----------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Queue event       | Consume `CmsOtpEmailRequestedV1` from SPEC 05. Resolve the opaque job ID through the existing Auth PostgreSQL deployment.                                                                             |
| Delivery record   | Reuse `auth.emailOtpDelivery` from SPEC 05. Maintain processing state, expiry, and the SES message ID when returned. Atomically claim work and discard the delivery payload when the job is terminal. |
| SES configuration | Configure the sender, region, and an optional configuration-set name. SPEC 07 supplies the configuration set.                                                                                         |
| Template          | Render the OTP and its expiry guidance into the text and HTML body. Take the recipient from the server-side delivery record.                                                                          |

## Implementation plan

1. Create the worker entry point and email template in `gootip-auth`. Package the worker separately using the current Lambda build conventions and pin the AWS SDK dependency. Extend release verification to cover the new artifact before adding infrastructure that uses it.
2. Implement atomic job claiming against Auth's delivery records. Check immediately before sending that the job is current and its challenge is pending and unexpired. Acknowledge stale jobs. On a known transient failure, release the job for retry within its remaining lifetime. Stop retrying terminal failures. Record ambiguous SES outcomes for diagnosis and leave recovery to an explicit resend. The worker must not generate new codes.
3. Connect the standard SQS queue to the worker using an event source mapping with partial batch reporting. Start with a small batch and a zero-second batching window. Set the visibility timeout using AWS guidance. Set the worker timeout and receive limit so useful retries fit within the OTP lifetime. Make expiry a separate hard check. Validate throughput against the SES sandbox send rate.
4. In Terraform, give the worker queue consumption and SES send permissions scoped to the designated queue and verified identity. Place the worker on the private network so it can access Auth PostgreSQL and SES through private HTTPS. Give it a dedicated database role limited to the delivery state and a narrow challenge validity lookup. Grant access to the delivery encryption key independently of Auth's signing secrets.
5. In the [local Floci environment](../../gootip-infra/README.md#local-floci-spec-18), configure the SQS event source mapping to invoke the packaged worker and send to SES v2 using `http://floci:4566` and test credentials. Use synthetic delivery records in an isolated local test database. Publish an opaque job reference and verify the SES message ID and rendered text and HTML through Floci's `GET /_aws/ses` mailbox. Exercise retry and DLQ behavior with synthetic jobs.
6. Run a reviewed AWS dev rollout with a verified sender and recipient. Verify SQS mapping concurrency, scoped IAM, and the worker's private PostgreSQL and SES connectivity. Confirm actual receipt in the test inbox, then enable the documented dev pilot and verify the role and session cutover from SPEC 05. Record redacted delivery evidence, queue age and DLQ checks, and the recovery procedure.

## Acceptance criteria

- [ ] A synthetic Auth job published to Floci invokes the packaged Node.js 24 worker through SQS. SES v2 captures the rendered email locally and the recorded SES message ID matches the captured message.
- [ ] A job published by Auth reaches the dedicated worker, SES accepts the request, and the code arrives in a verified dev inbox. The code completes the CMS sign-in for the pilot accounts.
- [ ] The HTML and text variants render the same instructions. The subject, SQS payload, DLQ payload, and diagnostic logs contain no code.
- [ ] A duplicate of a completed job and an expired, consumed, or superseded job cause no new SES call. Parallel invocations cannot both claim the same pending job. The tests cover an ambiguous SES response and demonstrate the documented resend behavior.
- [ ] A transient failure retries only the failed record in a mixed batch. Unprocessable events reach the DLQ and can be diagnosed from job metadata. Manual redrive cannot send an expired code.
- [ ] The worker uses a dedicated execution role, limited database access, and a verified sender. Auth's producer retains its own queue-only mail permission.
- [ ] Auth, worker packaging, and Terraform checks pass. Dev verification distinguishes queue acceptance, SES acceptance, and actual receipt.

## Decisions

- Use a native Node.js 24 TypeScript handler. The worker consumes SQS events, so an HTTP routing framework adds no functionality here.
- Keep templates versioned in the repository. Use SES v2 for delivery and keep the event configuration optional until SPEC 07.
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
- [Private connectivity to Amazon SES](https://docs.aws.amazon.com/ses/latest/dg/send-email-set-up-vpc-endpoints.html)
