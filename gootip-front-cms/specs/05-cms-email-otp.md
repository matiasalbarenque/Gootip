# SPEC 05 — CMS email verification and SQS publishing

> **Status:** Implemented
> **Depends on:** [CMS SPEC 02](02-better-auth-cms-client.md), [CMS SPEC 04](04-better-auth-silent-session.md), [Infra SPEC 04](../../gootip-infra/specs/04-private-postgres-migrations.md), [Infra SPEC 08](../../gootip-infra/specs/08-api-traffic-and-shared-auth-rate-limiting.md), and [Infra SPEC 18](../../gootip-infra/specs/18-local-floci-aws-emulator.md).
> **Date:** 2026-12-29
> **Objective:** Require a one-time email code for new staff CMS sessions and publish delivery jobs to Amazon SQS.

This is the first spec in the CMS email verification series. Implementation spans `gootip-auth`, `gootip-front-cms`, the privileged guards in `gootip-core`, and the SQS infrastructure in `gootip-infra`. [CMS SPEC 06](06-cms-otp-email-delivery.md) adds real email delivery. [CMS SPEC 07](07-ses-delivery-feedback.md) adds delivery feedback.

## Scope

**In**

- Require email OTP for both `admin` and `editor` accounts. Apply the rule in Auth so the shared sign-in endpoint, another OAuth client, or an existing password-only session cannot grant administrative access without verification. Storefront accounts with role `user` keep their current sign-in flow.
- Keep both verification steps on the CMS login screen. After a correct password, request delivery and display a code input, a resend action, and a way to restart sign-in. Send only to the verified email address on the account. Display a masked destination and use the same credential error for nonexistent accounts and wrong passwords.
- Use a six-digit code with a five-minute lifetime within a ten-minute sign-in challenge. Set a 60-second resend cooldown and allow at most three send requests per account in 15 minutes. Allow at most five failed verifications per challenge across resends. Keep the existing IP limits and add shared IP limits to the send and verify routes. Start a fresh password step when the pending attempt expires or runs out of guesses.
- Preserve the original OAuth request and PKCE state through verification. Permit silent authorization and Core token renewal while the verified Auth session is valid. Require a fresh code after sign-out or session expiry.
- Provide deterministic local mail capture and publish delivery jobs from the private Auth Lambda to a standard SQS queue in AWS dev. The second step displays that the request was accepted for sending when SQS accepts it. Surface a retryable error if Auth cannot enqueue the job.
- Use an encrypted standard queue and a dead-letter queue with scoped IAM. Publish a versioned, opaque job reference. Keep the email address and code in Auth-managed state with the challenge expiry. Validate the producer in AWS dev using test fixtures while staff enforcement remains disabled there until SPEC 06 verifies actual delivery.
- Document operator-assisted recovery. After verifying the user's identity through an independent channel, an authorized administrator updates and verifies the replacement email through the existing administrative workflow or a reviewed operator procedure. Revoke existing sessions and grants, then require the normal password and OTP flow again.

**Out of scope**

- Public launch, production SES activation, and storefront enrollment.
- The email consumer, templates, sender configuration, and SES feedback processing belong to SPEC 06 and SPEC 07.
- General password recovery, self-service email changes, recovery codes, and trusted-device exemptions.
- The future **Account Security** feature will let each user enroll and manage TOTP, passkeys, or both. That feature will define factor selection, step-up checks for adding or removing a factor, and recovery.

## Data model

| State                                                                                | Owner                  | Lifetime and behavior                                                                                                                                                                                                                                                        |
| ------------------------------------------------------------------------------------ | ---------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `auth.user.twoFactorEnabled` and schema required by Better Auth's `twoFactor` plugin | Auth PostgreSQL schema | Managed through a reviewed migration and staff provisioning. Enable the policy for eligible roles only after their destination addresses are verified.                                                                                                                       |
| Pending challenge and OTP in `auth.verification`                                     | Better Auth            | Bind the challenge to the account and pending sign-in cookie. Protect OTP values using the plugin's encrypted storage option. Consume on success and invalidate the previous code on resend.                                                                                 |
| Shared send and verification limits                                                  | Auth PostgreSQL        | Key IP limits by trusted source and route. Key send limits by internal account ID and failed verification attempts by the pending challenge. Apply atomic updates across Lambda instances.                                                                                   |
| Verification method on the Auth session and privileged access token                  | Auth                   | Record successful email OTP verification on the specific server-side session that passed the challenge. Derive the privileged token claim from verified session state, never from the user role alone. Core verifies the claim on requests that require `editor` or `admin`. |
| Original OAuth request and PKCE attempt                                              | CMS browser tab        | Keep the pending handoff while the verification screen is active. Discard it on cancellation, expiry, or successful callback. Keep the password and OTP out of URLs and browser storage.                                                                                     |
| `auth.emailOtpDelivery`                                                              | Auth PostgreSQL schema | Short-lived delivery record with a random job ID, challenge reference, recipient, encrypted code, expiry, and processing state. Invalidate on resend, successful verification, or challenge expiry. Remove the delivery payload once it is no longer needed.                 |
| `CmsOtpEmailRequestedV1`                                                             | Standard SQS queue     | JSON message with `version: 1`, `type: "cms-otp-email-requested"`, and `jobId`. The job ID resolves to the Auth record. The queue and DLQ contain only the job reference and contract fields.                                                                                |

## Implementation plan

1. Verify the installed Better Auth and OAuth provider versions against an isolated local database. Exercise the `twoFactorRedirect` response, the send and verify endpoints, and continuation of the signed OAuth request after OTP verification. Confirm hook ordering, actual delivery-failure behavior, and that direct API calls cannot skip the challenge. Record the contract in [Auth README](../../gootip-auth/README.md).
2. Add the reviewed Better Auth and delivery-record migration and manifest update under `gootip-auth/migrations/`. Wire email OTP, the verified-recipient check, and shared limits from `gootip-auth/src/auth/auth.ts`. Add the deterministic test mailbox for the sign-in suite and the SQS publisher. Exercise actual publication to a Floci standard queue using synthetic accounts and explicit local credentials. Use `http://127.0.0.1:4566` for host Auth and `http://floci:4566` for containerized Auth. Keep the sign-in suite runnable before SPEC 06 adds the email worker. Persist the delivery record before publishing, reuse its job ID for retries of the same publish attempt, and expire records that outlive their challenge. If publication fails, keep authentication pending and surface a retryable error.
3. Enforce OTP for staff at the Auth session and token boundaries when the feature is enabled. Cover staff creation, role promotion, pre-existing sessions, alternate OAuth clients, and any enabled token or refresh flow. Enforce the verified-session claim in the existing privileged Core guards under `gootip-core/src/config/auth/`. Verify the Auth and Core rollout locally. SPEC 06 owns dev activation once the sender and verified staff test accounts are ready.
4. Add the second step to `src/pages/login-page.tsx` and update `src/lib/auth-client.ts` and `src/lib/cms-oauth.ts`. Handle invalid or expired codes, blocked sends, and delivery failures. Continue the signed OAuth flow only after verification. Preserve exact callback, issuer, state, and PKCE validation. Reuse the same verified session for CMS SPEC 04 renewal.
5. Add the queue, DLQ, private SQS endpoint path, and scoped `sqs:SendMessage` permission for the Auth Lambda in `gootip-infra`. Document the recurring endpoint cost before applying a reviewed dev plan. Validate that a test request reaches the queue and that the event schema carries only the opaque job reference.
6. Document the local walkthrough, AWS dev producer smoke check, and recovery procedure in the Auth and infra READMEs. Record the producer contract and the dependencies for dev activation in SPEC 06.

## Acceptance criteria

- [ ] In local development, an `admin` and an `editor` can each submit valid credentials, retrieve an OTP from the test mailbox, verify it, and reach the original CMS destination. Valid credentials alone yield a pending challenge and no privileged authorization.
- [ ] Direct Auth calls, existing password-only sessions, and other OAuth clients cannot obtain or use privileged Core access without passing the OTP policy. Server-side role checks still reject an ordinary `user`. Ordinary storefront sign-in succeeds without an OTP prompt.
- [ ] Wrong credentials send no email. An expired, superseded, or already-used code cannot complete sign-in. Concurrent verification of the same code grants access at most once.
- [ ] The 60-second cooldown, three-send limit, and five-failure limit apply on the server across concurrent requests and instances. Resending does not restore the challenge's verification attempts. Existing trusted-IP limits continue to apply.
- [ ] Failure to enqueue a job is observable and leaves the challenge pending with a retry path. Email OTPs, passwords, cookies, and tokens are absent from queue payloads, application logs, metrics, and public test evidence.
- [ ] Reloading a protected route or renewing an expired Core token reuses a valid verified session. Sign-out or Auth session expiry requires a fresh interactive challenge.
- [ ] Staff recovery verifies the replacement address, revokes prior access, and restores access only after successful password and OTP verification.
- [ ] The local Auth SQS producer delivers an opaque `CmsOtpEmailRequestedV1` job to Floci. The test reads the queue to verify that it contains only `version`, `type`, and `jobId`.
- [ ] Auth publishes a test job to the AWS dev queue through private HTTPS using its own role, with permission scoped to that queue. The local automated suite covers the full sign-in flow using the mail capture path.
- [ ] Relevant CMS, Auth, Core, migration, and Terraform checks pass. The dev walkthrough captures redacted SQS publication evidence. Staff enforcement in AWS dev is gated on SPEC 06.

## Dev release verification

The synthetic dev sign-in verified that the delivery record and the SQS message
shared the same opaque job ID. The reviewed activation confirmed Auth stable
version 3 and Core stable version 2, validated both migration histories without
applying SQL, and passed the authenticated Core smoke using the storefront OAuth
flow. The workflow promoted the release after verification, and an independent
AWS read confirmed the active record matches both aliases. Staff OTP remains
disabled in dev until SPEC 06 verifies email delivery.
[Dev activation run](https://github.com/matiasalbarenque/Gootip/actions/runs/53037884978)

## Decisions

- Use Better Auth's email OTP as the initial second step. Keep the account security settings and stronger factor enrollment as a follow-up.
- Prioritize coss UI components for the CMS verification screen. Reuse the installed CMS components where they fit and use the [coss UI OTP field registry example](https://coss.com/ui/r/p-otp-field-4.json) as the starting point for the six-digit code input. Preserve keyboard navigation and support pasting the full code.
- Use a standard SQS queue and a versioned job reference. Auth owns challenge lifetime and code storage. A separate consumer owns SES delivery.
- Apply the second-step policy to staff accounts at the server boundary. A client-side flag or OAuth client ID alone would leave other entry points outside enforcement.
- Use an assisted recovery procedure for the initial staff audience.

## Risks

| Risk                                                     | Mitigation                                                                                                                                                                                                |
| -------------------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Compromised inbox or phishing                            | Treat email OTP as the first phase and plan TOTP and passkeys in Account Security. [OWASP MFA guidance](https://cheatsheetseries.owasp.org/cheatsheets/Multifactor_Authentication_Cheat_Sheet.html#email) |
| Authentication is enabled before email delivery is ready | Exercise end-to-end verification locally. Gate AWS dev staff enrollment on SPEC 06.                                                                                                                       |
| A publish request times out after SQS accepted it        | Reuse the same job ID within the attempt. SPEC 06 handles duplicate delivery of that reference.                                                                                                           |
| Older staff sessions or tokens retain elevated access    | Test the cutover across session restoration, token issuance, and Core authorization. Require verification evidence on privileged requests.                                                                |
| Staff lockout during rollout                             | Verify staff addresses and real dev deliveries before enforcement. Exercise assisted recovery with a test account.                                                                                        |

## References

- [Better Auth two-factor authentication](https://better-auth.com/docs/plugins/2fa)
- [Private connectivity to Amazon SQS](https://docs.aws.amazon.com/AWSSimpleQueueService/latest/SQSDeveloperGuide/sqs-internetwork-traffic-privacy.html)
