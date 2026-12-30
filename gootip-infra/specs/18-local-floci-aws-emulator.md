# SPEC 18 — Run Floci alongside the local Docker stack

> **Status:** Implemented
> **Depends on:** [SPEC 13](13-shared-local-postgresql.md), [SPEC 16](16-local-auth-container.md), and [SPEC 17](17-local-core-container.md).
> **Date:** 2026-12-30
> **Objective:** Add an optional local Floci environment for testing SQS, Lambda, SES v2, and SNS with the existing Gootip Docker stack.

Implement and verify this spec before starting the CMS email OTP series. Continue with [CMS SPEC 05](../../gootip-front-cms/specs/05-cms-email-otp.md), then [CMS SPEC 06](../../gootip-front-cms/specs/06-cms-otp-email-delivery.md), then [CMS SPEC 07](../../gootip-front-cms/specs/07-ses-delivery-feedback.md). This spec uses standalone fixtures so its verification can finish before the email feature code exists.

## Scope

**In:**

- Add `compose.floci.yaml` as an opt-in override for the `gootip-local` Compose project. Pin the Floci image to `2.7.0`. Keep the host endpoint at `http://127.0.0.1:4566` and provide a network address that Floci's Lambda containers can reach.
- Create a local bootstrap and smoke test for a standard SQS queue, a dead-letter queue, a small Node.js 24 Lambda invoked by SQS, a local SES sender, and an SNS topic with an SQS subscription.
- Verify the path from an SQS message through the fixture Lambda to captured SES mail. Verify delivery, bounce, and complaint events from SES through SNS into the feedback queue.
- Document startup, health, logs, smoke tests, and how to stop or recreate the emulator independently. Verify the new workflow alongside the existing PostgreSQL, Auth, and Core services without recreating them.

**Out of scope:**

- Changes to existing Compose files, images, ports, volumes, databases, or development commands for PostgreSQL, Auth, and Core.
- Running Auth or Core as emulated Lambda functions, adding a new hot-reload mode, or provisioning PostgreSQL through emulated RDS.
- Implementing OTP, the production email workers, or live AWS infrastructure changes. [CMS SPEC 05](../../gootip-front-cms/specs/05-cms-email-otp.md), [CMS SPEC 06](../../gootip-front-cms/specs/06-cms-otp-email-delivery.md), and [CMS SPEC 07](../../gootip-front-cms/specs/07-ses-delivery-feedback.md) define those features.

## Data model

| State                  | Owner and lifetime                                                                                                                                                               |
| ---------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Local Floci resources  | The emulator owns disposable queues, a topic, a function, an SES identity, captured mail, and configuration-set state. The bootstrap recreates these resources on a fresh start. |
| Smoke test messages    | Use synthetic payloads and per-run correlation IDs with fixture names under `gootip-floci-smoke`. Use the documented simulator addresses for SES feedback.                       |
| Shared PostgreSQL data | The existing PostgreSQL 18 container owns the application data and volume. Floci setup and smoke tests have no database dependency.                                              |

## Implementation plan

1. Add `gootip-infra/compose.floci.yaml`. Start only the `floci` service with the existing base Compose file and `--no-deps`. Bind the emulator port to loopback. Attach the Lambda executor to the Compose network and mount the Docker socket only into the opt-in emulator service. Add a readiness check using the documented Floci health endpoint.
2. Add `gootip-infra/scripts/floci_smoke.sh` and a small fixture Lambda under `gootip-infra/scripts/fixtures/`. Use an explicit local endpoint and test credentials for bootstrap and test commands. Verify network access from the fixture Lambda and use Floci's captured email endpoint with SMTP forwarding disabled.
3. Exercise the standard queue and SQS event source mapping. Confirm a synthetic message reaches the Node.js 24 Lambda and results in a captured SES message. Inject a retryable fixture failure and verify redrive to the DLQ after the configured receive limit. Run the test twice to verify repeatable setup and correlated assertions.
4. Configure SES v2 event publishing to SNS and subscribe the feedback queue. Use the simulator addresses to verify one delivery, bounce, and complaint end to end. Bound asynchronous waits and document observed emulator differences that matter to the CMS email workflow.
5. Update `gootip-infra/README.md` with the startup, smoke test, and independent stop commands. Verify that the existing PostgreSQL, Auth, and Core container IDs and health results remain stable across emulator startup and shutdown. Confirm the environment does not need live AWS access or real email credentials.
6. After the local environment and smoke tests pass, review the three CMS specs against the verified behavior. Update or restructure SPEC 05 for local SQS publishing, SPEC 06 for Lambda invocation and captured SES mail, and SPEC 07 for SES feedback tests only where the existing plans need to change. Record any emulator limitations and keep the existing AWS dev acceptance for real mail delivery, concurrency, IAM, and private connectivity. If a spec already fits the verified environment, record the review without changing it.

## Acceptance criteria

- [x] Floci starts and becomes healthy from the documented opt-in command, with the AWS-compatible API published only on loopback.
- [x] Existing PostgreSQL, Auth, and Core Compose files remain unchanged. Starting and stopping Floci leaves the running services, PostgreSQL volume, and current development commands intact.
- [x] The smoke test verifies SQS invoking the fixture Lambda, SES v2 capturing the generated message, and failed work moving to the DLQ. The run can be repeated against a fresh emulator without manual resource creation.
- [x] SES simulator sends produce the expected delivery, bounce, and complaint events through SNS and SQS. The smoke test uses synthetic data, test credentials, and the local endpoint.
- [x] The runbook documents emulator limitations and the three CMS specs have been reviewed after verification and before their implementation starts. Any changes reflect observed local behavior and preserve the AWS dev checks.

Verification on Docker Desktop confirmed that Floci 2.7.0 became healthy on
`127.0.0.1:4566`. PostgreSQL, Auth, and Core kept the same container IDs,
start times, and health status across Floci startup, recreation, and shutdown.
The PostgreSQL data volume stayed mounted, and both application health
endpoints returned HTTP 200 throughout.

Two consecutive smoke runs verified SQS invocation, SES capture, and DLQ
redrive after two failed receives. The complete smoke test passed after
recreating Floci with an empty SES mailbox and running with a clean shell
environment. The feedback queue received delivery, permanent bounce, and
complaint events with the expected SNS envelope and SES message IDs. The
complaint send also produced a delivery event with the same message ID.
[Local Floci runbook](../README.md#local-floci-spec-18).

The full offline infrastructure suite passed, including both Terraform
validations and the isolated policy checks. The CMS formatting, lint, and
type checks also passed.

The CMS spec review added Floci checks for Auth's opaque job publication in
[SPEC 05](../../gootip-front-cms/specs/05-cms-email-otp.md), the packaged
worker and captured email in [SPEC 06](../../gootip-front-cms/specs/06-cms-otp-email-delivery.md),
and feedback classification in [SPEC 07](../../gootip-front-cms/specs/07-ses-delivery-feedback.md).
Real inbox delivery, concurrency, IAM, private connectivity, and SES
suppression remain part of AWS dev verification.

## Decisions

- Use a separate Compose override so the existing local workflow remains available on its own.
- Keep PostgreSQL 18 in the current Docker service. The emulator is used for the AWS messaging and email workflow.
- Use short-lived fixture resources and explicit local SDK configuration. Keep the existing AWS Terraform roots and deployment workflow outside the local bootstrap.
- Retain AWS dev verification for behaviors that depend on AWS infrastructure or real email delivery.

## Risks

| Risk                                                                    | Mitigation                                                                                                                     |
| ----------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------ |
| Lambda runtime containers cannot resolve the emulator on Docker Desktop | Verify an SDK call from inside the fixture Lambda. Document the tested network and hostname settings.                          |
| The Docker socket gives the emulator Docker daemon access               | Use the pinned image only in the opt-in local service. Expose the API on loopback and run repository-owned fixtures.           |
| Local delivery or concurrency behavior differs from AWS                 | Document observed differences and retain AWS dev checks for real inbox delivery, mapping concurrency, IAM, and network access. |

## References

- [Floci 2.7.0 release](https://github.com/floci-io/floci/releases/tag/2.7.0)
- [Floci Lambda runtime and SQS event source mappings](https://github.com/floci-io/floci/blob/2.7.0/docs/services/lambda.md)
- [Floci SES message capture and event publishing](https://github.com/floci-io/floci/blob/2.7.0/docs/services/ses.md)
