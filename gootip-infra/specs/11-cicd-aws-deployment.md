# SPEC 11 — GitHub Actions CI and Authorized AWS Deployment

> **Status:** Implemented — bounded dev baseline
> **Depends on:** SPEC 02.1, SPEC 04, SPEC 06, SPEC 07.1, SPEC 09, SPEC 10, SPEC 10.1, SPEC 13, and Core SPEC 06
> **Date:** 2026-10-30
> **Baseline reviewed:** 2026-11-05
> **Objective:** Run reproducible monorepo CI and manually authorized, migration-gated AWS dev releases through GitHub Actions.

## Completion boundary — 2026-12-05 UTC

All twelve implementation steps are complete for the **manual dev baseline**.
The recorded release used one exact candidate, two separate protected approvals,
qualified migration validation, exact saved plans, bounded public/authenticated
acceptance, conditional active-pointer promotion, and verified plan retention.
Step 12's actual Terraform mock plan exercises rollback without changing AWS;
the final CI capability correction was separately authorized and applied.
Evidence and recovery procedures are linked below.

This is not a claim of additional live exercises or production readiness:

- Rollback was exercised with mocked providers, not by moving live traffic.
- Untrusted/fork PR behavior has workflow/trust-contract coverage; no external
  fork account/PR was created. Real cold installs and a BLOCKED required-check
  failure are recorded. The combined `full_deploy` mode has fixture coverage;
  this historical release exercised its phases through the isolated modes.
- Plan validity is capped at 24 hours; physical cleanup uses GitHub's best-effort
  hourly scheduler. No hard wall-clock deletion SLA is asserted.
- Per the owner's pragmatic dev direction, existing RDS/VPC baseline spending is
  not reopened as a release blocker. The earlier numerical budget-fit assumption
  is **not established**: the aggregate baseline forecast exceeds $10 and precise
  pipeline/runner attribution is unmeasured. Acceptance is a bounded review with
  those limits, preserving the existing budget, alerts, credits and expiry; no
  hard spending cap or unlimited routine-use allowance is promised.

These verification limits remain explicit follow-ups, not unperformed app applies,
SQL changes, live rollback, Organizations edits or cost changes hidden by closure.

## Current baseline

- [SPEC 10](10-final-dev-application-deployment.md#completion-boundary-and-handoff-to-spec-101) deployed Auth and Core on the shared HTTP API. [SPEC 10.1](10.1-dev-api-operational-validation.md#explicitly-deferred-coverage) completed the bounded operational handoff. Reuse the route and JWT authorizer matrix, live migration and runtime evidence, normal traffic, limiter, individual credential transitions, and corrected SQL monitoring. The 20 req/s burst and other deferred exercises retain their recorded limits and owners. Routine release acceptance uses bounded smoke checks.
- SPEC 02.1 owns the existing account-qualified backend and bootstrap IAM boundaries. SPEC 06 already owns the dev monthly budget, credit notifications, operational alarms, and log retention. Preserve SPEC 07.1 runtime hardening and SPEC 09 credential refresh, signing recovery, and aggregate connection headroom, including deployment overlap.
- The SPEC 06 decision to leave the dev operational-alert SNS topic without customer-managed KMS encryption is accepted for alerts containing no secrets or personal data. AWS-0095 is excepted only on `aws_sns_topic.operational_alarms`; resolving it with KMS is not a prerequisite for SPEC 11. Revisit if the alert data scope changes.
- Both private migration executors publish Lambda versions and have a `deployment` alias; Auth also has an operator-only `baseline` alias. Step 6 adopted the [API Gateway integrations](../api-gateway.tf) onto Auth/Core `stable` aliases and qualified permissions. The recorded initial active release still serves version 1 for both APIs.
- The current build and ZIP commands already normalize Auth and Core archive timestamps. Auth packaging validates the committed SQL manifest and reports migration package sizes. Core packaging emits the TypeORM manifest and ZIP digests. The pipeline consumes these outputs.
- The latest full offline infrastructure check validates both roots and passes the focused guardrails. `GootipTerraformDeployApplicationPermissions` renders to 5,498 characters against the 5,500-character internal limit after shortening a descriptive `Sid`; the limit is unchanged and CI continues to enforce it.

## Implementation progress and verification evidence

### Step 12 completed — 2026-12-05 UTC

The exact authorized bootstrap plan
`spec11-ci-api-version-activation-20261205T021826Z.tfplan`, SHA-256
`811673f145f3f7ba023293de9b276d4e7c84cc6b85c65239c25ce0bc4a49ef0f`,
was applied after all six checks passed in CI
[47468097114](https://github.com/matiasalbarenque/Gootip/actions/runs/47468097114).
Terraform reported **0 added, 1 changed, 0 destroyed**. The active deployment
policy is **v5**, attached only to `gootip-ci-deployment`; its full document
matches the reviewed after-state. Only the exact API PublishVersion/UpdateAlias
statement was added. Bootstrap lineage is unchanged and serial advanced
**209 → 210**. The plan is consumed and must not be reused.

A contextual simulation of the **actual attached policy after apply** returned
`allowed` for PublishVersion and UpdateAlias on both exact Auth/Core function
ARNs, and `implicitDeny` for both operations on an unrelated function. Organizations
allows the supplied regional context. This is policy-evaluation evidence, not a
live publication/alias-update exercise. No Lambda versions were published, aliases
moved, SQL invoked or `active.json` written in step 12.

The MFA source session expired before Terraform's initial state read; no apply
had started. AWS CLI still held a valid bootstrap session. That same verified
session was reused through temporary private SDK profile files, removed on exit;
no persistent credential configuration or permission was changed for login.
Diagnostic reads used the already authorized `gootip-dev` profile. No repeated
apply or fresh replacement plan was used.

CI verified **353 tests, 3 deselected, 105 subtests**, both roots, IAM guardrails,
TFLint and the clean-source Trivy scan. The focused bootstrap tests passed **10**;
the actual mocked rollback passed **2** with Terraform 1.17.1 and exactly the two
stable target-version changes. Focused Ruff and actionlint passed (the older local
linter's existing `ubuntu-26.04` label warning was narrowly excluded).
Cold-cache/frozen-install evidence and the actual failed-check BLOCKED state are
recorded from run `47467280445`; its later missing-package fixture failure was
reproduced locally and corrected by staging DB-config before the fixture and
making synthetic diagnostics visible. Both real dev approvals, failure/cancelled/
stale-plan coverage and the [recovery runbook](../README.md#dev-release-recovery-spec-11)
complete this bounded acceptance without another application deployment.

See [`step-12-recovery-acceptance.json`](../releases/dev/evidence/step-12-recovery-acceptance.json).
No full Terraform JSON, state, credentials or private job logs are committed.

### Step 12 initial verification and capability gap — superseded checkpoint

GitHub approval history independently confirms `matiasalbarenque` approved
Environment `dev` for prepare `47437554682` and activation `47461640219` as
two separate operations. Existing candidate, runner/history, active-pointer and
retention evidence is reused; no additional deployment or SQL invocation is
needed for the recovery rehearsal.

`tests/release_rollback.tftest.hcl` uses only mocked AWS/billing providers and
isolated Terraform test state. It creates a synthetic serving version 5 and
plans a return to version 1. With Terraform 1.17.1, both runs passed; verification
of the actual machine-readable plan found exactly two in-place stable-alias
updates, with only `function_version` changing 5 → 1. Code, configuration,
routes, integrations, database, networking, IAM, storage and outputs are no-op.
No live alias rollback was performed. The CI infrastructure job now repeats this
bounded rehearsal and fails if its exact scope/toolchain assertions fail.

The CLI promotion fixture now proves that **both** failed migration evidence
and failed smoke evidence leave the pointer writer uncalled. Existing state,
checksum, expiry, cancellation and approval-serialization fixtures remain in
force. CI PR/fork trust is checked as a credential-free workflow contract;
no external fork account/PR was created for this fixture. Historical PR CI
`47030243846` failed because its required infrastructure check failed, and the
live active main ruleset still requires all six strict checks. Real cache misses and completed frozen installs were recovered from Auth and
release-artifact jobs in run `47467280445`, without an additional build. That run
failed later because the new mock fixture ran before DB-config packaging; a clean
local reproduction confirmed the missing ZIP and passed after staging the existing
package. CI ordering and visible fixture diagnostics are corrected. GitHub marked
PR 52 head `b12c814` BLOCKED on that required failure; no merge was attempted.

This review found an operational gap masked by the no-op activation: CI deployment
lacks `lambda:PublishVersion` and `lambda:UpdateAlias` for Auth/Core APIs. Those
capabilities were previously added only to the human policy. Read-only simulation
returns `implicitDeny` for both APIs/actions; Organizations allows the supplied
regional context. The proposed CI-only statement adds exactly these two actions
on the two exact unqualified Auth/Core function ARNs, with no new principal,
PassRole, admin-function access, create/delete action or wildcard resource.
`UpdateAlias` authorizes the parent function and therefore covers all aliases
of these two functions; the saved-plan scope guard still permits only stable
alias updates. The official
[Lambda authorization reference](https://docs.aws.amazon.com/service-authorization/latest/reference/list_lambda.html)
confirms both operations require only their corresponding actions on functions.
Hypothetical-policy simulation allows the four intended cases and denies both
actions on an unrelated function. The ten focused bootstrap CI tests passed.

The full bootstrap plan is
`bootstrap/artifacts/plans/spec11-ci-api-version-activation-20261205T021826Z.tfplan`,
SHA-256 `811673f145f3f7ba023293de9b276d4e7c84cc6b85c65239c25ce0bc4a49ef0f`.
It contains only one policy update, with zero creates, deletes or replacements;
all existing statements, including conditional active-pointer permission, remain
unchanged. Bootstrap state is lineage
`17e4ec99-368a-0e0f-2f6b-dfef74b4610d`, serial 209. The operator authorized this exact plan; it remains unapplied pending final CI. That historical pending checkpoint is superseded by the authorized v5 apply
and effective-permission verification recorded above.

The [recovery runbook](../README.md#dev-release-recovery-spec-11) covers uncertain
apply, failed migration/smoke, cancellation, pointer-write ambiguity, and supported
rollback-as-a-new-release without reversing SQL or reusing stale candidate ETags.
Existing budget/credit evidence is sufficient for this bounded dev closeout;
aggregate baseline forecast exceeds $10 and exact pipeline/runner attribution
remains unmeasured. No cost audit, budget change, Organizations edit or unattended
application deployment is introduced. These limits must remain explicit at closure.

### Step 11 completed — 2026-12-05 UTC

[PR 51](https://github.com/matiasalbarenque/Gootip/pull/51) merged as
`b957f06e56c3181f9c8e9ee4285005f63f67b542` after all six required checks passed.
Local full verification passed 346 tests, 3 deselected and 98 subtests, both
Terraform roots and IAM guardrails; focused Ruff and actionlint also passed.

[Manual cleanup 47464304160](https://github.com/matiasalbarenque/Gootip/actions/runs/47464304160)
used `gootip-ci-cleanup` and succeeded. It removed and post-verified all **eight**
versions in the exact consumed prepare/activation directories, including their
saved binary, full JSON, record and retained DB-config input. Both consumed
prefixes are empty. No new planning, application apply, SQL, IAM change or active
pointer write was involved.

Between the pre-cleanup inventory and this run, scheduled cleanup
[47464097118](https://github.com/matiasalbarenque/Gootip/actions/runs/47464097118)
had already removed the **one expired** version. Its log and the version's
recorded age reconcile the difference: 27 initial plan versions, one scheduled
delete, eight manual deletes, **18 unexpired versions remaining**. The manual
report therefore correctly records 26 examined versions, eight removed, and zero
overdue versions before/after its own sweep. Independent post-run listing found
no expired versions or remaining consumed-prefix objects.

A private before/after inventory of **all 103 release object versions** matched
exactly, including the active pointer and candidate/artifact versions. The
adopted Auth/Core version-1 baseline remains represented by the retained active
API artifact hashes. No releases, Lambda versions, aliases, state or layers were
pruned. No distinct previous active record is fabricated for this first release.

The only uploaded artifact contains `plan-cleanup-report.json` and allowlisted
status/count/age fields. Its JSON SHA-256 is
`39af4de4f03f3b0b7511f5400d1f2682ccf47d37cd6a7770e5f67efdc16d821b`;
GitHub artifact `15908762595` reports expiry `2027-01-04T01:54:59Z`, verified as
30 days after creation. Future successful phase jobs invoke this same cleanup
workflow; their wiring has fixture/syntax coverage, not a second deployment.

Sanitized evidence is retained in
[`step-11-retention-47464304160.json`](../releases/dev/evidence/step-11-retention-47464304160.json).
Step 11 is complete for the documented dev retention policy and bounded live
verification. Hourly GitHub scheduling remains best effort, not a hard physical
deletion SLA; the 24-hour plan-validity check remains independent and enforced.
Step 12 was outstanding at this checkpoint and is now completed above.

### Step 11 retention implementation — 2026-12-05

The existing plan-only cleanup workflow now supports exact consumed-phase
prefixes, post-delete verification, and sanitized success/failure reports retained
as GitHub artifacts for 30 days. Successful prepare/activation jobs call it with
their own phase prefix; failed/cancelled jobs keep diagnostic inputs until expiry
or operator reconciliation. The unchanged hourly age-based sweep removes expired
object versions and delete markers. Reports expose overdue counts and remaining
ages; overdue discovery produces a warning and failed cleanup/verification fails
the job. No AWS permission expansion or application-root apply is involved.

The 24-hour plan-validity limit is distinct from physical object expiry. GitHub
schedules can be delayed/dropped, so this implementation does not claim a hard
24-hour deletion SLA. The operator runbook covers missed/failed cleanup and
manual dispatch. A hard deadline would require an independent scheduler/monitor;
that infrastructure is not introduced for the dev baseline.

The [retention/pruning runbook](../README.md#private-plan-retention-and-release-pruning-spec-11)
protects the active release, all alias/layer/state references and the previous
compatible stable baseline. All release objects and Lambda versions remain
retained. Any future pruning requires a separately reviewed exact version list;
it is not performed by plan cleanup. The first active release and the prior
adopted serving baseline both use Auth/Core version 1; no distinct earlier
active record is invented. Live consumed-plan cleanup and report-retention evidence are recorded above.

### Step 10 completed — 2026-12-05

[Activation run 47461640219](https://github.com/matiasalbarenque/Gootip/actions/runs/47461640219)
succeeded from main commit `305da49df5c245f286762ade7597358611a2e26c` using the
isolated `apply_reviewed_activation` mode. GitHub's approval history confirms
`matiasalbarenque` approved Environment `dev`; the agent did not approve it.
The exact saved plan SHA-256
`6b7b3a86149516f9f2c98ef7f8771271cb567b95617ec083d19d194da767dd50`
passed artifact, configuration, expiry and state checks before apply. Terraform
reported **0 added, 0 changed, 0 destroyed**. The plan is now consumed and must
not be reapplied. Preparation and all other planning/apply modes were skipped.

Fresh validate-only calls used Auth runner 4 and Core runner 3. Both histories
matched step 9 with no pending migrations; no SQL was applied. Auth/Core
`stable` versions remained 1 / 1, with the exact alias-targeted API integrations.
All five public/unauthenticated smoke checks passed. The protected test verified
database-backed Auth login and JWT issuance, anonymous-write rejection, and a
JWT-authorized Core draft create/read/archive. The private test session was
revoked. The disposable archived product remains in the database; it was never
published and was not physically deleted.

The conditional promotion and its version/digest/encryption read-back passed.
An independent read using the diagnostic identity confirmed the resulting
`active_release` record, exact candidate identity, stable/runner versions,
manifest/history hashes, and activation evidence:

- Key: `releases/dev/active.json`
- VersionId: `nDrQojtbUmerHuET8JpkSAkJFKRiMkVJ`
- SHA-256: `2fe49b0c95b688a6415238b7b2436eeee9ea132f512815b2556996b1cb0dc532`
- Encryption: `AES256` (SSE-S3)
- Candidate commit: `a49616a69cde3dbab6c6713330f93cf6bd2ad22e`
- Application state: unchanged lineage
  `f4031d9b-2183-c01e-38b7-9637ee7e7f07`, serial **110**, S3 VersionId
  `NVhzjD8dJ66Mm6Vl7gcMqEfzjwspH1DQ`

Sanitized evidence is retained in
[`step-10-activation-47461640219.json`](../releases/dev/evidence/step-10-activation-47461640219.json).
Raw job logs and read-back files remain private under the ignored plan directory.
Step 10 is complete. At this checkpoint steps 11–12 still required retention
and recovery acceptance; both are now completed above. The actual prepare and
activation approvals are recorded independently. No live alias rollback was exercised by this run.

### Step 10 permission and isolated activation route — 2026-12-05

The operator authorized and applied the exact bootstrap plan
`bootstrap/artifacts/plans/spec11-active-pointer-promotion-20261205T005509Z.tfplan`,
SHA-256 `4b6502ec6f76ad3c8b448c9a88b2bae53fd96d04e4ff3af619c064fc2891ba4e`.
Terraform reported **0 added, 1 changed, 0 destroyed**. Deployment policy `v4`
exactly matches the reviewed after-state and is attached only to
`gootip-ci-deployment`. Its only addition is `s3:PutObject` on the exact
`releases/dev/active.json` object. Bootstrap lineage is unchanged; serial advanced
from 208 to 209. The application state and active pointer were not modified.
The existing opt-in variable was enabled as an input; no Terraform source changed.
Future bootstrap planning must preserve `active_pointer_promotion_enabled=true`
unless revoking this capability is an explicitly reviewed change.

The earlier Organizations result used incomplete request context. Read-only
simulation with `aws:RequestedRegion=us-east-2`, `aws:SecureTransport=true`,
`s3:ResourceAccount=254234664925`, and
`s3:x-amz-server-side-encryption=AES256` returned `AllowedByOrganizations=true`.
Before the grant it returned `implicitDeny`; adding the exact proposed statement
only in simulation returned `allowed`. After applying v4, the same contextual
simulation against the actual attached policies also returned `allowed`. The
activation binary and its stored JSON were compared with Terraform 1.17.1 and
matched exactly; application state remains serial 109 at the recorded S3 version.
This does not establish a live write or
identify an SCP. No Organizations change or further cost investigation is needed
for this bounded activation; a real conditional write remains untested.

The isolated `apply_reviewed_activation` mode pins activation plan run
`47447090199`, its exact binary/record versions and digest, planning commit
`b1e29e75425d1340e36e28b686da513b090ac4d3`, and the historical candidate
`a49616a69cde3dbab6c6713330f93cf6bd2ad22e`. It preserves the protected `dev`
approval, rejects any resource action, checks current state/configuration and
expiry, and revalidates Auth 4 / Core 3 once without applying SQL. Migration
histories must match step 9. It then applies only the saved no-op binary, checks
stable versions 1 / 1 and exact alias integration URIs, and runs public and
authenticated acceptance checks. The dedicated test credentials stay in protected
`dev` secrets. The Core operation creates a private draft and archives that exact
disposable product; the archived test row is retained, not physically deleted.
The session is revoked, including on failure where possible. Only successful
checks permit a conditional pointer write, followed by exact VersionId, digest,
and SSE-S3 read-back. No prepare, SQL apply, or activation was run while preparing
this route; step 10 remains open until its live acceptance succeeds.

### Exact candidate preparation completed — 2026-12-04

Candidate publication `47434083168` and prepare planning `47434952649` used
commit `a49616a69cde3dbab6c6713330f93cf6bd2ad22e`. Private read-only review
`47435296872` verified the binary, JSON, record, and retained DB-config ZIP.
The user explicitly authorized binary SHA-256
`5d7e784d26313592880d096a81ac316d6e26ec10e3bb2060b1ed62d19b853e09`.

[Apply run 47437554682](https://github.com/matiasalbarenque/Gootip/actions/runs/47437554682)
passed the required `dev` approval and all exact-plan, workspace-input,
configuration, expiry, and pre-apply state checks. Terraform reported **0 added,
2 changed, 0 destroyed**: only the Core migration runner and its deployment alias.
Post-apply checks verified the candidate runner version and alias target, and
confirmed identical serving application/stable-alias fingerprints before and
after preparation. The saved plan is consumed. The pre-apply state serial was
108; an independent post-apply serial was not retrieved with the expired local
credentials and is not asserted. No migration was invoked, no application was
activated, and `active.json` was not promoted. Step 8 is complete for this
candidate; step 9 was later completed independently for this candidate. Steps
10–12 retain their separate live-verification boundaries.

### Deployment preflight read correction — 2026-12-04

Run `47417332456` stopped before fetching or applying its reviewed plan. CloudTrail
confirmed `GetAlias20150331` was denied to `gootip-ci-deployment` for the unqualified
Auth function ARN (request `e4a1acfa-77ee-411b-bb55-69705f428d93`). The proposed
deployment policy adds only `GetAlias` on the exact Auth/Core function ARNs and
`GetFunctionConfiguration` on their qualifiers. Alias reads cover all aliases of
those functions; they are not IAM-restricted to `stable`. Existing migration-runner
read policies already cover the later runner checks. Promotion remains disabled.

Release-state failures now report the AWS CLI operation and sanitized error code.
The reviewed-prepare state download uses the existing current-object read grant
and still rejects a returned VersionId different from the head/state-record
identity; it does not require new state-version access.

The saved bootstrap plan
`bootstrap/artifacts/plans/spec11-deployment-preflight-read-20261204T202905Z.tfplan`
has SHA-256 `6e2d06abe0538b98cb599c475ee1a1ab85b816735f7143bd2453cd0ca47d7406`.
It changes only `aws_iam_policy.cicd["deployment"]` in place, with no creates,
deletes, replacements, or output changes. Its policy is 1,583 compact characters.
The user authorized this exact plan and it was applied on 2026-12-04 after
revalidating the SHA-256, bootstrap identity, canonical backend, saved source,
plan age, remote state, and active policy against the approved before-state.
Terraform reported 0 added, 1 changed, 0 destroyed. The active policy is version
`v3`; its complete content matches the approved after-state and its attachment
to `gootip-ci-deployment` was verified. Bootstrap lineage remains
`17e4ec99-368a-0e0f-2f6b-dfef74b4610d`, with serial advancing from 207 to 208.
The plan is consumed. Private evidence is stored beside it in `.apply.log` and
`.applied.json`. No deployment retry, migration, activation, or active-pointer
write was performed under this authorization. The global Terraform
configuration digest includes bootstrap files, so a saved application
plan must not be reused after this source change without matching its recorded
configuration identity; prepare a newly reviewed application plan when it differs.

### Refreshed candidate and private prepare review — 2026-12-04

Publication run [47422236929](https://github.com/matiasalbarenque/Gootip/actions/runs/47422236929)
completed for commit `9339b674d199749afe303ce158ae393e12623ef5`.
Its candidate record is
`releases/dev/candidates/9339b674d199749afe303ce158ae393e12623ef5/47422236929/67b681c9b2f70fc00182d44cec42013b31f07cd276d60c0f5843ee5044705ea2.json`,
VersionId `RhLZii_o6pM2U2cfkvFUWQBXiO3Db5I6`, SHA-256
`67b681c9b2f70fc00182d44cec42013b31f07cd276d60c0f5843ee5044705ea2`.
Prepare run [47423010754](https://github.com/matiasalbarenque/Gootip/actions/runs/47423010754)
uses that exact candidate and commit, with plan reference `spec11-prepare-9339b67-1`.
The private review workflow and reader are pinned to this run and candidate;
they only retrieve and verify the saved binary, JSON, and record. They do not
plan or apply infrastructure. No prepare apply, migration, activation, or
active-pointer write is authorized by this read-only review update.

This section distinguishes repository implementation from remote service evidence.

| Plan steps | Status | Evidence and remaining boundary |
| --- | --- | --- |
| 1 | Complete within the recorded CI verification boundary | All six required checks and the full infrastructure cycle pass. Actual cold frozen installs and a failed required check with PR BLOCKED were observed; untrusted/fork trust has fixture coverage without creating an external fork PR. |
| 2 | Complete; exact candidate published and activated | Four Auth/Core ZIPs and the pinned CA layer pass reproducibility/layout/hash/manifest/size checks. Publication `47434083168` produced the exact candidate later prepared, validated and activated in `47461640219`. Earlier historical candidates remain separate. |
| 3 | Complete | Bootstrap provisioning and trust correction are complete. GitHub Actions successfully assumed all four roles through OIDC in diagnostic run [47007620786](https://github.com/matiasalbarenque/Gootip/actions/runs/47007620786); account and assumed-role ARN checks passed. This validates authentication only, not the roles' deployment permissions or an application deployment. |
| 4 | Candidate storage path verified | The private, versioned, SSE-S3 artifact bucket is provisioned with TLS-only bucket policy, public-access blocks, and bucket-owner enforced ownership. The successful candidate publication exercised the scoped artifact write/read path. |
| 5 | Complete; exact private review/apply exercised | Preparation `47434952649` and activation `47447090199` bound private binary/JSON/record/input versions, configuration and state. Their approved exact files were applied and consumed; stale/expired/altered inputs fail closed. Do not reuse historical plans. |
| 6 | Complete; adopted baseline verified | Auth and Core `stable` aliases point to immutable version `1`; API integrations and qualified permissions were verified, and all five bounded smoke checks passed. These two versions are the initial adoption baseline. The candidate publisher's run `47122366694` is not this baseline. |
| 7 | Implemented; bounded release exercised | Candidate publication, exact reviewed prepare, isolated migration validation, and exact reviewed activation completed for the same candidate with serialized protected jobs. The combined full_deploy mode has fixture coverage but was not invoked for this historical candidate. |
| 8 | Complete; exact prepare applied and verified | Run `47437554682` applied the user-authorized saved plan after `dev` approval: 0 added, 2 changed, 0 destroyed. Candidate runner/alias checks and unchanged serving application/stable-alias fingerprints passed. No migration, activation, or active-pointer promotion ran. |
| 9 | Complete; candidate migration histories validated | Run `47442098847` validated the exact candidate through OIDC: Auth runner version 4 and Core runner version 3 matched their candidate code hashes and manifests. Both validations succeeded with no pending migrations; history SHA-256 values are recorded below. No SQL was applied. |
| 10 | Complete; active release verified | Run `47461640219` passed the fresh dev approval, applied the exact no-op activation plan, revalidated migration histories without SQL, verified stable aliases/integrations and public/authenticated smoke, and conditionally promoted active.json. Independent S3 read-back matched the exact version/digest and SSE-S3. |
| 11 | Complete; bounded retention verified | Run `47464304160` removed/verified eight consumed versions; scheduled run `47464097118` removed one expired version. No overdue versions remain. The sanitized report has verified 30-day retention; all 103 release versions remain identical. Automatic phase cleanup and the operator-reviewed pruning runbook are merged. GitHub scheduling is best effort. |
| 12 | Complete for bounded dev acceptance | Both dev approvals, real cold install/check blocking, failed migration/smoke, cancellation/stale-plan rejection, mocked alias-only rollback and the recovery runbook are recorded. The separately approved 0/1/0 CI capability plan is applied in policy v5 and effective scope is simulated. Verification/cost limits remain explicit above. |

Step 9 evidence for candidate commit `a49616a69cde3dbab6c6713330f93cf6bd2ad22e`,
candidate record SHA-256
`4066eae09c763148be7e4eda29f446f574ef985c5b8a9b5ed5e9da1694b595f2`, run
[47442098847](https://github.com/matiasalbarenque/Gootip/actions/runs/47442098847):

| Service | Runner version | Migration manifest SHA-256 | Status | History SHA-256 | Pending |
| --- | ---: | --- | --- | --- | --- |
| Auth | 4 | `71d904de09d84ae8f99f48e49dea9a5d888ec8d4c7f3192a78ce19312718d158` | `succeeded` | `8e1500183e9e0c09bcc8cdd36232c1323b3dfcd70cada4c16062357c7bc5ab38` | None |
| Core | 3 | `da6f760085bb58163320af39f2abcbe69745df003630134c08ab019a84075c86` | `succeeded` | `a3e7a7a527589968494e0157e4dec733ab549cb4295fd657e582f2a962983032` | None |

The run resolved each deployment alias to the exact candidate runner version
and verified its published code hash before invocation. The isolated mode made
one `validate` request per service, Auth first. Prepare and activation jobs were
skipped; no apply runner, Terraform, activation, or `active.json` promotion ran.

### Recovery runbook — offline and read-only paths

- **Plan or approval failure/cancellation before apply:** stop and retain the
  sanitized diagnostic and exact plan record. The concurrency group prevents a
  later run from cancelling an in-progress run; a manual cancellation still
  stops it. Downstream activation requires successful prerequisites and has no
  `always()` promotion path. Do not apply a partial or expired plan. Recheck the
  exact plan digest, configuration, state identity, and expiry before any
  separately reviewed retry.
- **Uncertain activation or interruption after apply:** freeze subsequent
  releases. Do not promote `active.json` or retry activation. Reconcile the
  exact run and saved plan against Terraform state, both stable alias targets,
  candidate function versions/code hashes, and current Auth/Core migration
  histories using the qualified `validate` protocol. If the aliases diverged
  from the intended candidate, prepare a fresh Terraform plan that restores
  only the previously verified compatible function versions; review and
  approve that exact saved plan before applying. Verify both aliases and run
  bounded smoke checks afterward. Never directly edit an alias or automatically
  roll back database history, credentials, or signing state.
- **Pointer-write interruption:** first determine from the exact S3 object
  versions whether the conditional promotion committed. Reconcile the pointer,
  aliases, and candidate record before deciding whether a new release record
  is needed. The pointer write is last and uses the prior ETag (or
  `If-None-Match: *`); never repeat it blindly.

The failed-migration fixture exercises the promotion entry point with all AWS
calls mocked and asserts that the active-pointer writer is never called and no
promotion result is emitted. Workflow-contract fixtures also assert that
promotion follows successful migration revalidation and bounded smoke checks,
and is not run with `always()`. These checks do not simulate a Terraform alias
rollback. `test_publish_release_artifacts` separately verifies that the prior
active-record digest and S3 VersionId are retained as recovery inputs; an alias
rollback still requires its own reviewed Terraform plan.

After adding the failure-path fixture, the focused release/retention set passed
20 tests. Both `scripts/verify_fast.sh` and `scripts/verify_full.sh` passed with
328 tests, 3 deselected, and 80 subtests; the full check also passed the three
offline IAM guardrail tests and configuration-rendering checks.

Active-pointer permission was checked separately against the latest recorded
applied deployment policy: policy version `v3` was verified as attached after a
plan that changed only exact Auth/Core alias and function-configuration reads.
Promotion was recorded as disabled, and no later IAM apply is recorded. The
current Terraform opt-in `active_pointer_promotion_enabled` also defaults to
`false`. At that checkpoint no `s3:PutObject` grant for `releases/dev/active.json` was
established. The separately approved v4 apply recorded above supersedes this
permission checkpoint; it does not authorize a release activation.

### Activation, retention, and cost readiness — 2026-12-05

The isolated activation-plan run
[47447090199](https://github.com/matiasalbarenque/Gootip/actions/runs/47447090199)
is bound to candidate commit
`a49616a69cde3dbab6c6713330f93cf6bd2ad22e`, record key
`releases/dev/candidates/a49616a69cde3dbab6c6713330f93cf6bd2ad22e/47434083168/4066eae09c763148be7e4eda29f446f574ef985c5b8a9b5ed5e9da1694b595f2.json`,
VersionId `Y4zooPwcz9lTJqbMYQhzwWktFdF.xDSB`, and record SHA-256
`4066eae09c763148be7e4eda29f446f574ef985c5b8a9b5ed5e9da1694b595f2`.
At `2026-12-05T00:21:15Z`, its private plan record still matched the current
configuration digest and state identity (lineage
`f4031d9b-2183-c01e-38b7-9637ee7e7f07`, serial `109`, state object VersionId
`vsbWQYtykpnFf7SUufw.MMZIhk8FeYlV`). The exact plan SHA-256 is
`6b7b3a86149516f9f2c98ef7f8771271cb567b95617ec083d19d194da767dd50`;
it records zero create, update, delete, or replacement actions and expires
`2026-12-05T23:31:08Z`. Preserve this plan while those identities and expiry
remain valid; this was the pre-activation checkpoint. The plan was subsequently
consumed by successful activation run `47461640219` recorded above. Step-9 evidence remains validate-only. Activation revalidates each service once
and requires the same history hashes before applying the saved plan.

The role-policy simulation for the exact active-pointer ARN returned
`explicitDeny` with `AllowedByOrganizations: false` under its supplied context.
This is not proof of the actual OIDC job's `PutObject` outcome, and it does not
identify an Organizations policy. No Organizations change, IAM apply,
activation, or pointer write was made. Do not promote until an authorized
read-only investigation establishes effective access through a separately
approved change. This historical diagnostic is superseded by the contextual
simulation and authorized IAM apply recorded above.

Cleanup workflow run
[47451911467](https://github.com/matiasalbarenque/Gootip/actions/runs/47451911467)
used the dedicated cleanup role and succeeded. The pre-run inventory found
only one version older than 24 hours:
`plans/spec11-plan-only-diag-043d984/47232691874/prepare/terraform-plan-diagnostic.log`,
VersionId `0n54Qcl1n6b71eoizq9IKnAbt.6uOIyl`. A post-run version listing confirmed
that exact version is absent and the current activation plan VersionId
`Zd04rF29GPu0WV7MFoJH03W2zqUsvLsm` remains. No release artifact was targeted.

The initial focused fixture run passed 28 tests across private-plan
cleanup, promotion validation, plan expiry, migration validation, smoke checks,
and deployment workflow contracts. They cover failed migration/smoke evidence,
expired plans, cancellation retention, and serialized approvals without
mutating a release. No live rollback or two-approval activation was exercised;
those acceptance items remain open.

### Follow-up cost attribution and OIDC context — 2026-12-05

CloudTrail event `1cf11598-0a93-444b-9412-8825f0c54481` confirms run
`47447090199` assumed `gootip-ci-deployment` through GitHub OIDC with subject
`repo:matiasalbarenque@47302620/Gootip@1448606097:environment:dev`, audience
`sts.amazonaws.com`, and session `step10-resolve-47447090199`. The trust policy
requires that exact subject and audience. That job resolved the candidate and
created a plan; it did not attempt `s3:PutObject` on `active.json`.

The earlier `SimulatePrincipalPolicy` request was **not** a replay of the job's
S3 request. It simulated the IAM role and supplied only
`aws:SecureTransport=true` and `s3:ResourceAccount=254234664925`; it did not
execute under the OIDC session or provide an observed `PutObject` request
context. It returned `AllowedByOrganizations=false`, which is a useful warning
for that simulated context, not proof of the job's active-pointer outcome and
not identification of an SCP statement or condition. `ListPoliciesForTarget`
is denied to both available local principals. The missing read path is an
authorized Organizations management-account principal able to call
`organizations:ListParents`, `organizations:ListPoliciesForTarget`, and
`organizations:DescribePolicy` to enumerate the account's root/OU/account
attachment chain and read each applicable SCP. Alternatively, an Organizations
administrator can provide that chain and the exact policy JSON and confirm
which statement/condition applies to this role and resource. No Organizations
or IAM change is indicated for diagnosis.

Cost Explorer data is estimated for **2026-12-01 through 2026-12-04**
(exclusive end date 2026-12-05), and excludes Credit/Refund records for gross
usage. The service/usage breakdown is:

| Service / usage | Gross cost (USD) | Attribution |
| --- | ---: | --- |
| RDS `db.t3.micro` instance | 1.4760 | Existing dev database |
| RDS GP2 storage and transfer | 0.2535 | Existing dev database |
| VPC endpoint hours and bytes | 0.8300 | Existing required Secrets Manager endpoint |
| Secrets Manager secrets and requests | 0.3139 | Existing application/runtime secrets |
| EC2 Other, gp3 volume | 0.0680 | Existing support infrastructure |
| EC2 `t4g.micro` compute | 0.0001 | Existing support infrastructure |
| S3 requests, storage, and transfer | 0.0026 | Account total; may include SPEC 11 artifact/plan activity |
| API Gateway | 0.000008 | Existing API |
| Lambda, KMS, CloudWatch, SNS, Glue | 0.0000 | No gross charge reported in this period |
| **Total gross usage** | **2.9441** | Estimated |

Credit records total `-$2.9441` for the same period, effectively offsetting
reported gross usage to zero so far. This is consistent with the `FREE`/`ACTIVE`
account plan, which showed `$117.468491` remaining and expiry
`2027-04-08T15:54:39Z`. Credits affect the amount payable while eligible and
unexpired; they do not change this budget's usage calculation, which explicitly
excludes credits. Cost Explorer resource-level attribution is not enabled at
the payer, so the exact SPEC 11 S3 increment cannot be separated from the
account-wide S3 total. The resource-level query was denied with the explicit
reason that payer-side Cost Explorer resource granularity is opt-in; enabling
it was not attempted. GitHub hosted-runner charges are outside AWS Cost Explorer
and were not measured here.

The `$10` monthly dev budget reports `$2.944` actual and `$26.746`
forecast. Its single configured notification is an actual-cost email alert at
80% (`$8`); notification state is `OK`. There is no forecasted-cost alert.
Cost Explorer's current gross monthly forecast excluding credits is `$26.274`;
the two AWS forecast products differ by about `$0.47`, but both are materially
above budget. The forecast is not a charge certainty, and the data is estimated.
The main recurring cost drivers are the existing RDS instance and VPC endpoint,
not the release workflow. An offline savings scenario to evaluate—not apply—is
scheduled RDS stop/start during agreed idle hours; at the observed instance
rate, a 12-hour daily stop could save roughly `$5.54` per 30-day month in
compute, while leaving storage and backup costs. Confirm application,
migration, and operator availability before proposing any such change. While
credits cover eligible charges, that saving preserves credits rather than
reducing the current cash bill; after credits expire or are exhausted, it could
reduce cash charges. Keep the required VPC endpoint and do not remove it for
savings.

Local verification on 2026-11-13:

- `gootip-infra/scripts/verify_full.sh` passed both Terraform-root validations, the offline IAM/policy comparisons, and its focused tests: 215 tests, 3 deselected, 50 subtests, plus 3 full-cycle IAM tests. It reported zero guardrail failures; policy-size and attachment warnings remain recorded, including the 5,498-character application policy.
- `python3 -m unittest scripts.tests.test_release_artifacts` passed all 3 focused release-record tests.
- Ruff format check, Ruby YAML parsing of `.github/workflows/ci.yml`, and `git diff --check` passed. These are local checks; no AWS credentials or live AWS changes were used.

Remote GitHub evidence observed on 2026-11-13:

- Workflow run [42687813049](https://github.com/matiasalbarenque/Gootip/actions/runs/42687813049) completed successfully on 2026-11-09 for commit `007b5256e98f9ceb44bc21b83c7d0fc1f4dd2f20`. All six required CI jobs passed. That run used `verify_fast.sh`; it does not verify the newly wired full check.
- The remote `Protect main` ruleset (ID `26728033`) is active and requires the six job contexts currently listed in `.github/rulesets/main.json`. This confirms the ruleset configuration, not a deliberate failed-check blocking test.
- The remote `dev` GitHub Environment lookup returned HTTP 404. Required reviewers, branch restrictions, and approval behavior are therefore not verified and are not ready for cloud workflows.
- No live AWS account, OIDC roles, S3 artifacts, Terraform plans, or deployment were inspected or changed in this implementation pass.

Remote gate recheck on 2026-12-02:

- GitHub's `dev` Environment exists with `matiasalbarenque` as required reviewer, `prevent_self_review=false`, and `main` as its only allowed branch. The branch policy was confirmed through the GitHub API.
- Explicit-profile STS checks for `gootip-bootstrap-admin` and `gootip-terraform-deploy` returned account `254234664925`. No CI role was assumed or provisioned.
- Read-only checks found the canonical `us-east-2` bootstrap state object (serial 188, 77 resources; latest S3 version last modified 2026-11-05), the application state object, versioning, SSE-S3, public-access blocks, bucket-owner enforcement, and no current bootstrap lock object. The exact bootstrap state key has 188 versions; its latest lock-key entry is a delete marker, not an active lock.
- `s3:GetBucketPolicyStatus` is not allowed to the bootstrap role. This does not alter the independently verified bucket public-access configuration; do not broaden IAM to bypass the denial.

Local SPEC 11 step 3 implementation and verification:

- `bootstrap/cicd.tf` declares separate planning, publishing, deployment, and cleanup roles. Trust requires `aud=sts.amazonaws.com` and an exact subject: `main` for planning/publishing/cleanup and `environment:dev` for deployment. Planning has read-only application-state access and exact lock access; publishing is restricted to content-addressed dev releases; deployment can pass only Auth/Core API and migration execution roles and excludes the `lambda_db_config` capability; cleanup is restricted to private plan objects and versions.
- Bootstrap CI lifecycle permissions are in a separate exact-scope managed policy to preserve the existing policy-admin quota. The ordinary CI roles do not manage OIDC trust or IAM identities.
- Focused `terraform test` runs passed: `tests/cicd.tftest.hcl` (5/5) and `tests/iam.tftest.hcl` (35/35). `scripts/check_iam_policy_guardrails.py` passed with the new policies rendered; the existing application deployment policy at 5,498 characters and observability policy at 6,133 characters remain close to their limits.
- The approved saved plan `bootstrap/artifacts/plans/spec-11-step-3.tfplan` (SHA-256 `b825f0304e6d85f305a06fc0922e16afa693e89b7fab2244c64072b6d6734961`) contained 20 creates, 2 in-place policy updates, and no deletes or replacements. The exact file was applied after its hash and the `gootip-bootstrap-admin` caller identity were verified. AWS completed both in-place updates, then denied `iam:CreatePolicy` for `GootipBootstrapCicdAdminPermissions`; bootstrap state advanced from serial 188 to 189. Read-only follow-up found no CI resources in Terraform state, no such policy, and no matching attachment to `GootipBootstrapAdmin`.

IAM denial investigation on 2026-12-02:

- CloudTrail event `85e41b54-c4ea-4b8a-8a64-b90204d6e6fd` records `CreatePolicy` at `2026-12-02T23:33:04Z` in account `254234664925`, by `arn:aws:sts::254234664925:assumed-role/GootipBootstrapAdmin/gootip-bootstrap`, using Terraform 1.17.1 / AWS provider 6.68.0. AWS returned `AccessDenied`: “no identity-based policy allows the iam:CreatePolicy action.” Request ID: `d4efac12-10b2-4f51-9772-f576cbcc5f72`; authorization-details reference: `f2krjjdqhb47mods833gkzv5w`. The denied event has `requestParameters: null`, so CloudTrail did not preserve the submitted path or tags.
- The saved plan shows the attempted resource as `name = GootipBootstrapCicdAdminPermissions`, `path = /gootip/bootstrap/`, with `Name`, `project`, `env`, and `managed_by` tags. This forms the exact policy ARN in the active `ManageExactCicdAdminPolicy` grant. That grant has no conditions; therefore no request-tag condition was missing. `iam:TagPolicy` is also allowed on that exact ARN. The plan confirms intended arguments, not the omitted wire request parameters.
- CloudTrail event `08e93803-5e1d-41d1-960c-7cfe6441567f` shows the same assumed-role access key creating the new default version of `GootipBootstrapPolicyAdminPermissions` at `23:33:03Z`, one second before the denial. The role session began at `23:33:00Z` through MFA-authenticated `AssumeRole` event `f340e2ae-d864-4898-8ae0-edfdd9639699` by IAM user `gootip`; that event contains no inline session `Policy`, `PolicyArns`, or session tags. The role has no permissions boundary or inline policies; its five attached managed policies are `GootipBootstrapPolicyAdminPermissions`, `GootipBootstrapAdminPermissions`, `GootipBootstrapDiagnosticsPermissions`, `GootipBootstrapStatePermissions`, and `GootipBootstrapDeploymentPolicyAdminPermissions`. Current `SimulatePrincipalPolicy` allows `iam:CreatePolicy` on the exact ARN, matches `GootipBootstrapPolicyAdminPermissions`, and reports Organizations allows the action. This supports, but does not prove, an IAM propagation race between setting the new default policy version and the create call. No persistent ARN/path, tag-condition, boundary, session-policy, or Organizations blocker was demonstrated.
- No permission changes were made. The minimum operational correction is to allow IAM propagation and use a fresh MFA bootstrap session before any future apply; do not broaden the grant. `gootip-dev` already had `cloudtrail:LookupEvents` and `iam:SimulatePrincipalPolicy`, so no diagnostic permission was added. The bootstrap role itself lacks `cloudtrail:LookupEvents` and `iam:SimulatePrincipalPolicy`; if those checks must be run under that identity, the missing read-only actions are exactly `cloudtrail:LookupEvents` (resource `*`) and `iam:SimulatePrincipalPolicy` (resource the exact `GootipBootstrapAdmin` role ARN), but the alternate read-only identity sufficed.
- A bootstrap plan was generated from state serial 189 at `bootstrap/artifacts/plans/spec-11-step-3-recovery-20261202.tfplan`, SHA-256 `3f277479ca45c69e8a87d526aec67c8222bf1fb69018113e00fde721a2351ba4`. It contained 20 creates, 0 updates, 0 deletes, and 0 replacements: one GitHub OIDC provider, four CI roles, five policies, and ten policy attachments. It was bootstrap-only; no SPEC 11 step 4 application-root resources were included. The exact plan was later authorized and its failed partial apply is recorded below; it is consumed and must not be reused.

Bootstrap recovery apply attempt:

- Before apply, the exact plan hash matched, `gootip-bootstrap-admin` identified as account `254234664925` / `GootipBootstrapAdmin`, and remote state matched lineage `17e4ec99-368a-0e0f-2f6b-dfef74b4610d`, serial 189. Only `bootstrap/artifacts/plans/spec-11-step-3-recovery-20261202.tfplan` was applied.
- Terraform successfully created `aws_iam_policy.bootstrap_cicd_admin_permissions` at `arn:aws:iam::254234664925:policy/gootip/bootstrap/GootipBootstrapCicdAdminPermissions` and attached it to `GootipBootstrapAdmin`. Read-only inspection confirmed default policy version v1 and the reviewed exact grants for the four CI role ARNs, four CI policy ARNs, and GitHub OIDC provider ARN. No permissions were broadened.
- The apply then returned `AccessDenied` (“no identity-based policy allows” the requested action) for nine create calls: `iam:CreateOpenIDConnectProvider` (request `f2bd9559-daef-42c1-bf7f-bf079e2a28eb`); `iam:CreateRole` for deployment (`daffcaed-3b65-454a-adb2-98e0deb5905b`), planning (`f4cb1b33-cf61-4f7e-a04b-df2bb9e567c0`), cleanup (`cea29c27-c37b-4bec-8d70-9d2a82b17475`), and publishing (`6b52e68e-e784-430f-8cc2-6022d6b98cbc`); and `iam:CreatePolicy` for publishing (`3aaa0a24-9f72-45de-a540-251da233d207`), deployment (`e75f12bc-d35f-4ebd-a353-c191538cb8db`), cleanup (`6536b753-8ad5-4753-a13a-e4fa1ce1e9f9`), and planning (`a692630c-aabf-4669-a28e-bc5b13a28d2c`). The OIDC authorization reference was `2uul6echbfpqe4a0gxhioym3u`; each denied request returned its own authorization-details reference in the Terraform output. The other nine planned attachments were not created.
- Bootstrap state advanced to serial 190 with the same lineage. It records only the new lifecycle policy and its bootstrap-role attachment among SPEC 11 managed resources. Exact, read-only queries under `gootip-dev` returned `NoSuchEntity` for the GitHub OIDC provider, all four roles, and all four CI policies; the bootstrap role has the new lifecycle-policy attachment. No CI trust policies or CI attachments were provisioned. `GootipBootstrapAdmin` lacked `iam:GetRole` for direct role inspection, so exact `GetRole` reads were made with the alternate read-only identity rather than adding inventory permissions.
- Because the denied calls immediately followed creation and attachment of the reviewed lifecycle policy, IAM propagation remains a plausible explanation, but is not proven. Per the stop condition, no further apply or plan was attempted. The failed plan is consumed; resolving the authorization behavior and creating a new plan require separate review and authorization. SPEC 11 step 4 remains local-only and was not included or applied.

Permission and recovery-plan recheck:

- Read-only checks verified the active identity as `GootipBootstrapAdmin` in account `254234664925`, the exact lifecycle-policy attachment, default policy version `v1`, and bootstrap state serial 190. No permissions were changed.
- Using the existing `gootip-dev` diagnostic identity, `iam:SimulatePrincipalPolicy` was run separately for each action/ARN pair: `CreateOpenIDConnectProvider` and `TagOpenIDConnectProvider` on the exact GitHub provider ARN; `CreateRole` and `TagRole` on each of the four exact CI role ARNs; and `CreatePolicy` and `TagPolicy` on each of the four exact CI policy ARNs. All 18 decisions were `allowed`, matched `GootipBootstrapCicdAdminPermissions`, reported Organizations allowed, and had no missing context.
- A new plan was generated from bootstrap state serial 190 at `bootstrap/artifacts/plans/spec-11-step-3-recovery-post-permissions-20261202.tfplan`, SHA-256 `4b4aa322b13ef9a3c59cd49a18746e53ad10ed125ad20422aa0ecfe199fca53c`. It is applyable and contains exactly 18 creates, 0 updates, 0 deletes, and 0 replacements: one OIDC provider, four roles, four CI policies, four role-policy attachments, and five deployment-capability attachments. It contains no changes to the bootstrap lifecycle permission policy or its attachment and no step 4 application-root resources. This saved plan is pending independent approval; it has not been applied. The prior propagation explanation remains a hypothesis, not a demonstrated cause.

Bootstrap provisioning apply and verification:

- After separate approval, the exact saved plan above was rechecked by SHA-256, caller identity, and state serial 190, then applied by filename. Terraform reported `Apply complete! Resources: 18 added, 0 changed, 0 destroyed.` Bootstrap state is now serial 191 in the same lineage. No other plan was applied.
- Read-only AWS checks confirmed the GitHub OIDC provider at `arn:aws:iam::254234664925:oidc-provider/token.actions.githubusercontent.com`, issuer `token.actions.githubusercontent.com`, and audience `sts.amazonaws.com`.
- Exact `GetRole` reads confirmed all four roles and their trust: planning, publishing, and cleanup require `repo:matiasalbarenque/Gootip:ref:refs/heads/main`; deployment requires `repo:matiasalbarenque/Gootip:environment:dev`. Each trust also requires audience `sts.amazonaws.com` and federates only through the exact GitHub OIDC provider.
- Exact policy reads confirmed all four CI policies at default version v1, each attached to its corresponding role. The deployment role additionally has exactly five reviewed deployment capability policies attached: base deployment, API Gateway, application, Auth migrations, and Core migrations. The bootstrap lifecycle policy remains default v1 and attached only to `GootipBootstrapAdmin`.
- At first live assumption, CloudTrail recorded `aud=sts.amazonaws.com`, branch subject `repo:matiasalbarenque@47302620/Gootip@1448606097:ref:refs/heads/main`, and Environment subject `repo:matiasalbarenque@47302620/Gootip@1448606097:environment:dev`. Only these claim values were inspected; the JWT was not logged or published.
- Bootstrap trust now uses those exact immutable subjects: `main` for planning, publishing, and cleanup; `environment:dev` for deployment. No wildcards were introduced. Terraform tests assert these subjects and reject incorrect branch, environment, and legacy subjects.
- The reviewed trust-correction plan `bootstrap/artifacts/plans/spec-11-step-3-oidc-subject-correction-20261203.tfplan` (SHA-256 `1875bca1246aa50df95da47f769b4547532015fb447dc81ac24eba3e7f307cd3`) was applied after rechecking the exact file, bootstrap identity, and state serial 191. Terraform reported `0 added, 4 changed, 0 destroyed`; state advanced to serial 192. The plan changed only the four roles' `assume_role_policy`; role permissions and identities were unchanged.
- Read-only `GetRole` checks verified all four active trust subjects and `aud=sts.amazonaws.com`. Diagnostic run [47007620786](https://github.com/matiasalbarenque/Gootip/actions/runs/47007620786) then successfully assumed planning, publishing, cleanup, and deployment roles. Each job's `sts:GetCallerIdentity` check confirmed account `254234664925` and the expected assumed-role ARN. Deployment waited for and received the protected `dev` Environment approval. The diagnostic made no resource-changing AWS calls; role permissions beyond authentication and an application deployment were not tested.
- `.github/workflows/oidc-diagnostic.yml` is a manual workflow on `main` with four independent jobs, each granting only `id-token: write`, assuming one fixed role for 15 minutes, and verifying the returned account and role using only `sts:GetCallerIdentity`.

Local SPEC 11 step 4 implementation:

- `artifacts.tf` declares the account-qualified deployment artifact bucket, `prevent_destroy`, all four S3 Block Public Access controls, bucket-owner enforced ownership, versioning, SSE-S3, and a bucket policy denying requests without TLS. Outputs expose only its non-sensitive name and ARN.
- `tests/artifacts.tftest.hcl` verifies the storage configuration and TLS-deny policy. `terraform fmt`, `terraform validate`, and the focused artifact test passed. CI role policies define scoped object access, but live CI publication/consumption has not been validated; no bucket-level grants were added.
- Dev reconciliation on 2026-12-03: `application_runtime_deployment_enabled` and `core_runtime_deployment_enabled` are now true because the corresponding active Lambda functions, API routes, and managed resources exist in AWS and application state. `api_preparation_enabled` remains false. Auth and Core deployment inputs were checked against AWS and state; the local ZIP SHA-256 digests match each deployed `$LATEST` `CodeSha256`, so enabling these flags does not propose Lambda code updates.
- The previously rejected plan `artifacts/plans/spec-11-step-4-artifact-storage-rejected-not-applicable-20261203.tfplan` is retained and explicitly marked not applicable (SHA-256 `5ec1599359117918466f83e8a4ac9e1df8eab4dc50676d95e26325b540456d07`). It proposed 6 bucket creates, 2 policy updates, and 58 deletes after the inactive runtime flags hid deployed resources. Do not apply it.
- The SNS topic-policy and Secrets Manager endpoint-policy differences in that rejected plan were caused by the inactive runtime flags removing the corresponding alarm/runtime principals and secret grants from configuration. With the deployed runtimes represented as enabled, both policies reconcile without changes. Planning also exposed missing inputs: `better_auth_url` is now the active API HTTPS origin in `environments/dev.tfvars`; the existing app-secret ARN, already present in state and the managed read policy, is supplied through ignored local `.env.aws-dev`. The deploy role denied `secretsmanager:DescribeSecret`, so no direct DescribeSecret verification was available; no secret value was read or changed.
- The reviewed saved plan was `artifacts/plans/spec-11-step-4-artifact-storage-reviewed-20261203.tfplan` (SHA-256 `3b4ae575403714a2e91074f502598f9cf3e1a561630e07ec56dd05bc405ef3e5`). It was approved and applied by exact filename. AWS denied the first `CreateBucket` call with `AccessDenied` because the assumed `GootipTerraformDeploy` role has no identity-based allow for `s3:CreateBucket` on `arn:aws:s3:::gootip-deployment-artifacts-254234664925`; Terraform created no bucket or other planned resources. The remote application state advanced from serial 103 to 104 during the failed apply and contains no artifact bucket resource (100 resources). Treat this saved plan as consumed; do not retry it. No IAM permissions were changed. A minimal permission correction and a fresh saved plan require separate review and approval.
- The bootstrap correction adds exact-bucket S3 create, tag, refresh-read, and configuration permissions to the existing human-only `GootipTerraformDeployDatabasePermissions` policy. This reuses its current attachment rather than exceeding the human role's ten-policy attachment limit; the policy is not attached to any of the four CI roles. The grants do not include the state bucket, bucket/object deletion, or general S3 administration. Tests assert the account-qualified bucket ARN, us-east-2 and exact request-tag conditions, the requested versioning/encryption/public-access/ownership/TLS-policy writes, the provider's exact-bucket refresh reads, and exclusion from all four CI role policies.
- The saved bootstrap plan `bootstrap/artifacts/plans/spec-11-step-4-artifact-iam-reviewed-20261203.tfplan` (SHA-256 `ade3b8759ee4282bfb4b925ce9f04106379d00c2a8878bf2f3270714bc039aa6`) was separately approved and applied by exact filename. Apply completed with 0 creates, 1 in-place update, and 0 deletes. The live default policy version was verified to contain the exact-bucket grants; bootstrap state advanced from serial 192 to 193. The resulting policy is 5,432 non-whitespace characters. No role, attachment, CI policy, or state-bucket grant changed.
- The publisher-prefix plan `bootstrap/artifacts/plans/spec-11-publisher-iam-prefix-20261203.tfplan` (SHA-256 `0726bcbff01aeb6142c004d2d279a37f6101667ef308a0d22fc93cf3d75993e4`) was applied by exact filename after verifying the `GootipBootstrapAdmin` identity, state lineage, serial 193, and that the planned prior publishing policy matched current state. Apply completed with 0 creates, 1 in-place update, and 0 deletes. The active policy version is `v2`; read-only IAM inspection confirmed the narrow `s3:prefix` patterns, exact `active.json` read, five artifact ZIP layouts, and candidate JSON access. Bootstrap state advanced to serial 194.
- The new full application-root plan, `artifacts/plans/spec-11-step-4-artifact-storage-post-iam-20261203.tfplan` (SHA-256 `82be05ab7a1bb0ee48ef48c077583b2ae0967ec6b5c476265b4dc870a44660f1`), was applied by exact filename after review/approval. Apply completed with 6 creates, 0 updates, and 0 deletes. AWS verification confirmed the bucket is in us-east-2 with versioning enabled, all four public-access blocks enabled, SSE-S3 encryption, bucket-owner enforced ownership, required tags, and the TLS-only deny policy. Application state advanced from serial 104 to 105. The earlier pre-IAM application plan remains consumed and must not be reused.
- `.github/workflows/publish-dev-release.yml` is a manual-main-only candidate publisher. It calls the credential-free CI workflow, reproducibly builds and verifies the four ZIPs and RDS CA layer, then uses a short-lived GitHub artifact only to transfer the validated bundle to a separate publisher job. That job revalidates before OIDC role assumption, reads the exact active pointer if present, preserves and verifies exact versions for unchanged services, and publishes content-addressed objects plus a candidate record at `releases/dev/candidates/<commit>/<run-id>/<record-sha256>.json`. It verifies each uploaded/read object by exact bytes and records S3 VersionIds in the candidate. The publisher cannot write/delete the active pointer, and this workflow does not deploy or activate anything.
- The bootstrap policy change in `bootstrap/cicd.tf` replaces the broad release-object resource with the five exact Auth/Core/RDS-CA ZIP key shapes, adds `GetObject` only for `releases/dev/active.json`, and adds read/write only for JSON records under `releases/dev/candidates/*/*/`. It grants no active-pointer writes, release deletes, or access outside the artifact bucket. The applied policy is version `v2`; the successful candidate publication below exercised it.
- Successful candidate publication on 2026-12-03: GitHub run [47122366694](https://github.com/matiasalbarenque/Gootip/actions/runs/47122366694), commit `e3b60806d9a1488cd0028381a404dc80610f9a38`, published Auth and Core candidate artifacts. Candidate record key: `releases/dev/candidates/e3b60806d9a1488cd0028381a404dc80610f9a38/47122366694/ac2313ecafd3e787db3ddd3f033ca8ab120171fd7e99927290b6a71fc1261c9e.json`; record SHA-256: `ac2313ecafd3e787db3ddd3f033ca8ab120171fd7e99927290b6a71fc1261c9e`; record S3 VersionId: `RrxI1aubhr_GbnnH0LoTIoWBXce1drz4`. Exact-version downloads matched all recorded digests: CA layer `5ya80.5veZoLWKOkG6A_xeZyIg_aCwh8`, Auth API `DPbf.Oynj.W.ZbyNn3TzOdZdJegCQHGD`, Auth migration `UrRx6N7hOH__3Z.ESDosz.SKUjbVmmxG`, Core API `9iQCWgwYa6pGdKDbB10sqJ_Mp1CRuPhq`, and Core migration `6PhYYD.6jZyFkyqH_vtx5rRv7kYQg7M0`. Candidate Terraform configuration digest `ff8ed02c843a628252f62a72e05ead886de524ef64074b446f019d00e8564afe` matched the repository configuration at publication.
- Candidate compatibility check: exclude the published candidate from alias adoption. Exact-version record inspection shows its Auth and Core API artifact hashes equal the live `$LATEST` code hashes, but its Core migration ZIP hash (`ade7ead7aa2b36c02b2409ceedc54b4b9ca5508cb3659fdb99e6229a9183342e`) differs from the live Core migration function hash (`268949d4350a91e291ff6dde212b6b3af5f4406cdeb5ac2a36bc4cf1ea24a798`). The candidate is a release bundle, not an API-only adoption input; this transition uses only exact live Auth/Core API ZIPs and does not run or adopt migration artifacts. The live functions have only `$LATEST`; the plan publishes immutable versions from those exact live ZIPs while preserving function configuration. The active pointer remained unchanged; no deployment, migration, alias modification, or activation occurred. The live artifact bucket policy was not readable with available permissions and remains unverified; do not expand permissions for that inspection.
- Step 5/6 implementation and plan evidence (2026-12-03): PR #8 merged as `da5897edcf17557c3969a71ea7c551a2d413ead1`; all six required checks passed. The exact Terraform 1.17.1 plan was `artifacts/plans/spec-11-step-6-alias-adoption-additive-20261203.tfplan`, SHA-256 `9135b67a5cdf1a401c55661864680ad9cc42206bd626c846e8a545afd4c398c4`. Before apply, its age was under 24 hours, the hash and exact 16-create/4-update scope matched, caller was account `254234664925` / `arn:aws:sts::254234664925:assumed-role/GootipTerraformDeploy/gootip-deploy`, and state was lineage `f4031d9b-2183-c01e-38b7-9637ee7e7f07`, serial 105. The plan was generated from the same Terraform configuration as the integrated commit (configuration digest `f812df3e66d7cf657d693f17264c1d54057b058f74c168437fde206734c3cea3`). It contained no deletes/replacements, sensitive changes, or changed outputs. The first plan made with Terraform 1.16.5 remains explicitly rejected.
- Apply attempt and stop (2026-12-03): Terraform applied only the exact approved filename above and returned failure. AWS denied `lambda:PublishVersion` on the exact Auth and Core function ARNs; request IDs were `0ab7e635-e656-4db1-bf58-bd43c0a7c8d7` and `70b9feb0-0011-4567-ae28-dd4ce1857cf1`. No IAM permission was changed and no retry was attempted. The private apply log is `artifacts/plans/spec-11-step-6-adoption-20261203/apply-terraform-1.17.1.log`. Post-failure reads confirmed the same live Auth/Core code hashes, each function still has only `$LATEST`, no aliases exist, no stable alias permissions exist in Terraform state, and both API integrations still target the unqualified functions. Terraform state retained the same lineage but advanced from serial 105 to 106; it now records `publish=true` on the two Lambda function resources while their version remains `$LATEST`. Treat the plan as consumed and the state as partially updated; any permission correction or new plan requires separate review/authorization.
- Bounded read-only API checks after the failed apply returned HTTP 200 for `GET /api/health`, `GET /.well-known/openid-configuration` (issuer and `jwks_uri` present), `GET /api/auth/jwks` (one key), and `GET /api/products`. These checks made no application writes. The existing API continued serving because neither integration changed.
- Alias-adoption IAM preparation (2026-12-03): live IAM inventory showed `GootipTerraformDeployApplicationPermissions` attached to both `GootipTerraformDeploy` and `gootip-ci-deployment`; it was not expanded because that would grant version publishing to CI. The first design put the grants in `GootipTerraformDeployDatabasePermissions`, but its rendered document would exceed the AWS managed-policy 6,144-character limit; its saved plans are marked `REJECTED-policy-size-*` and must not be applied. The design reuses the already-attached, human-only `GootipTerraformDeployAdministrativePassRole` managed policy, avoiding both the shared CI policy and an eleventh policy attachment. The resource scopes below are based on the [AWS Lambda Service Authorization Reference](https://docs.aws.amazon.com/service-authorization/latest/reference/list_awslambda.html), which identifies the `function` resource type for these actions, and Lambda's documented qualified ARN forms for aliases and versions.
- The reproducible bootstrap planning entry point is `bootstrap/scripts/plan_spec11_alias_adoption_iam.sh`. It requires the non-secret dev inputs from `.env.aws-dev`, explicitly restores the account/foundation phase flags, maps the existing application and RDS secret ARNs to bootstrap variable names, supplies the exact KMS/VPC endpoint/API IDs and Core route-permission flag, selects `GootipBootstrapAdmin`, removes the default plan CLI argument, and generates a timestamped plan. Its post-plan guard accepts only one in-place update to `aws_iam_policy.deployment_administrative_pass_role`, a change to its `policy` field only, unchanged outputs, the expected existing PassRole statement plus the six reviewed Lambda statements, exact actions/resources/condition, and a rendered policy below the repository's 5,500-character budget. The first attempt with default phase flags generated `REJECTED-unsafe-defaults-spec-11-step-6-alias-adoption-iam-20261203.tfplan` (SHA-256 `cc6b540d6d504b450aa30b296049ccda542a9fb4aa8c55fbb8a70b8c58f39b8b`) and proposed 11 deletes; lifecycle protections stopped planning and it was not applied. A second attempt without the recorded VPC endpoint and Core migration log inputs also proposed unrelated policy changes; it is retained as `REJECTED-unrelated-policy-drift-spec-11-step-6-alias-adoption-iam-20261203.tfplan` (SHA-256 `4f1c21bd969c6efcc43d5133769cac5a3bbdbccf56f990386a08e652f26775fa`) and was not applied. A subsequent otherwise-correct plan was rejected by an obsolete checker assertion expecting an inline policy's `role` field; it is retained as `REJECTED-checker-stale-inline-assertion-spec-11-step-6-alias-adoption-iam-20261203T165403Z.tfplan` (SHA-256 `f3bbda9d2d835a32578efb4735f30f9f39b200186868177f1a0b61a70b1a95f5`) and was not applied.
- The initial review candidate is `bootstrap/artifacts/plans/spec-11-step-6-alias-adoption-iam-20261203T165451Z.tfplan` (SHA-256 `35281ae8477732ae1056e475f9ff5742d5d74f72898470a32d2282bb28096670`), generated with Terraform 1.17.1. It contained exactly 0 creates, 1 in-place update, 0 deletes, and 0 replacements. It was later applied under separate explicit authorization as recorded below; it is consumed and must not be reused.
- Broad IAM test comparison used the same dev `TF_VAR_*` inputs and bootstrap provider profile on the current checkout and detached baseline `98ffea3`: each run reported 22 passed, 4 failed, 9 skipped. After moving the grants into the human-only managed policy, the current broad suite again reported 22 passed, 4 failed, 9 skipped. The same four failures occurred on both: the OIDC trust test expects the old owner/repository subject format while configuration uses numeric owner/repository IDs; two runtime-boundary assertions assume only app/RDS or Core-role test ARNs despite ambient role-secret ARNs from `.env.aws-dev`; and the temporary Core-secret creation test conflicts with those same ambient ARNs. These are pre-existing test/input-isolation failures, not regressions from this grant. The focused `alias_adoption.tftest.hcl` verifies exact actions, resources, principal condition, human-only attachment, and policy-size budget. No migration, candidate activation, or `active.json` write occurred.
- Version-publication recovery analysis: with provider `hashicorp/aws` 6.68.0, refresh records the newest listed version and currently sees `$LATEST`. The provider calls `PublishVersion` on update only when code/config changes or `publish` changes. Since the failed apply persisted `publish=true` in Terraform state and the HCL is already `true`, the next unchanged plan will not publish a version. Do not reuse the consumed adoption plan. A separate reviewable recovery is required: either publish both exact live functions with explicit `lambda:PublishVersion` calls after the IAM grant is approved, then refresh and review a fresh adoption plan; or use a separately approved, targeted Terraform `publish=true -> false` state-only transition followed by a distinct `false -> true` plan that publishes. Neither recovery path is authorized or executed here; both must confirm the live code hashes/configuration before publication and produce a new adoption plan for separate approval.

### 2026-12-03 IAM apply and recovery status

This status update supersedes the earlier "not applied" IAM-candidate status and any recovery wording above that predates the apply. Under explicit user authorization, the exact saved plan `bootstrap/artifacts/plans/spec-11-step-6-alias-adoption-iam-20261203T165451Z.tfplan` (SHA-256 `35281ae8477732ae1056e475f9ff5742d5d74f72898470a32d2282bb28096670`) was applied with Terraform 1.17.1 after confirming the caller, plan age/hash/scope, and bootstrap state. Apply reported 0 added, 1 changed, 0 destroyed. The active `GootipTerraformDeployAdministrativePassRole` policy is default version `v5`, 1,879 compact characters, and `AttachmentCount=1`; it is attached to `GootipTerraformDeploy` and absent from `gootip-ci-deployment`. Bootstrap state lineage remains `17e4ec99-368a-0e0f-2f6b-dfef74b4610d`, serial advanced from 195 to 196. The saved plan is consumed.

Post-apply effective-permission checking found a blocker: `lambda:GetAlias` for `stable` was denied using the deployment-role profile; AWS reported the authorization resource as the unqualified Auth function ARN, while the applied statement scoped `GetAlias` to the qualified `:stable` ARN. The deployment role has no `iam:SimulatePrincipalPolicy`; the existing diagnostic identity `gootip-dev` was available, so no simulation grant was added. `GetPolicy` for qualifier `stable` returned `ResourceNotFound`. The deployment role's read-only observations confirmed only `$LATEST` for Auth and Core, with code hashes `/ckrvTYtqrcFFmvJrAdUgIYvIr5IJeNPD82etTu0M+0=` and `tamAPDL1nn8RWVRLLMFzlVMSvqOmpPnUT7xLGmCuCOg=` respectively. The API Gateway integrations still point to unqualified functions. No versions, aliases, Lambda permissions, integrations, migrations, or activation state changed.

Publication/adoption proposal for separate review only: after a separately approved IAM correction and re-verification of the exact live code hashes, publish each exact Auth/Core function once with `lambda:PublishVersion`; then refresh through a new application plan and independently review the adoption plan. The expected application plan should be limited to stable aliases, alias-qualified Lambda permissions, and API Gateway integration changes, with no deletes, replacements, migrations, or activation resources. Since Terraform state already has `publish=true`, an unchanged plan will not publish. Do not use a `false -> true` toggle without its own separately reviewed plan. This proposal was not executed.

### 2026-12-03 corrected IAM apply and verification

After the user authorized preparation only, the authorization-reference review corrected the scope matrix:

| Actions | Resource scope in candidate | AWS authorization interpretation |
| --- | --- | --- |
| `lambda:PublishVersion`, `lambda:CreateAlias` | Exact unqualified Auth/Core function ARNs | Function-level APIs; no qualifier is granted. |
| `lambda:GetAlias`, `lambda:UpdateAlias` | Exact unqualified Auth/Core function ARNs | AWS authorizes these against the parent function resource. This necessarily permits reading/updating aliases on either named function; IAM cannot narrow these grants to only `stable`. |
| `lambda:GetFunctionConfiguration` | Exact Auth/Core function ARNs with `:*` qualifier | Read-only configuration reads for published versions and aliases whose qualifier is determined at runtime; scope remains limited to the two named functions. |
| `lambda:GetPolicy`, `lambda:AddPermission` | Exact Auth/Core `:stable` alias ARNs | Alias policy read/write only; `AddPermission` retains `StringEquals lambda:Principal = apigateway.amazonaws.com`. |

The focused Terraform test asserts these function/qualifier shapes and checks the exact actions, resources, condition, policy attachment, and size budget. `terraform test -filter=tests/alias_adoption.tftest.hcl` passed. The IAM Access Analyzer `ValidatePolicy` run reported no findings for the rendered policy. The existing diagnostic profile `gootip-dev` also simulated the proposed Lambda statements without adding permissions: `PublishVersion`, `CreateAlias`, `GetAlias`, and `UpdateAlias` were allowed only on the unqualified function ARN; `GetFunctionConfiguration` was allowed on `:stable` and numeric `:42`, not unqualified; `GetPolicy` and condition-qualified `AddPermission` were allowed on `:stable`, not unqualified or `:42`. This is custom-policy/resource-scope evidence, not a simulation of the deployment role's full effective permissions.

The guarded generator `bootstrap/scripts/plan_spec11_alias_adoption_iam.sh` was updated to require this matrix and the canonical dev inputs. The resulting plan was `bootstrap/artifacts/plans/spec-11-step-6-alias-adoption-iam-20261203T173256Z.tfplan`, SHA-256 `0392970f0277b888a358e26cf312be4181bbf02c47d37f3e965232857f24ecb7`. Before apply, its age was under ten minutes, the hash and exact scope matched, the caller was `arn:aws:sts::254234664925:assumed-role/GootipBootstrapAdmin/gootip-bootstrap`, and bootstrap state was lineage `17e4ec99-368a-0e0f-2f6b-dfef74b4610d`, serial 196. Terraform 1.17.1 reported exactly 0 creates, 1 in-place update, 0 deletes, and 0 replacements: only the `policy` field of `aws_iam_policy.deployment_administrative_pass_role`; outputs were unchanged. Under the user's subsequent explicit apply authorization, that exact plan was applied and Terraform reported 0 added, 1 changed, 0 destroyed. The plan is consumed. The active policy is version `v6`, 2,129 compact characters, `AttachmentCount=1`, attached to `GootipTerraformDeploy` and not `gootip-ci-deployment`; bootstrap state advanced to serial 197 with lineage unchanged.

Read-only calls using `GootipTerraformDeploy` now return `ResourceNotFoundException` (not `AccessDenied`) for `GetAlias(stable)` and `GetPolicy(stable)` on both Auth and Core. `ListVersionsByFunction` still shows only `$LATEST` for each function. Thus authorization now passes the previous blocker, but the stable aliases and their policies do not yet exist. No version publication, alias adoption, migration, API integration change, or `active.json` update was performed. These require separate authorization.

### 2026-12-03 authorized live publication and adoption

Under the user's explicit publication-only authorization, each operation used `AWS_PROFILE=gootip-terraform-deploy`, `AWS_REGION=us-east-2`, and one CLI attempt with `--code-sha256` and the just-read `--revision-id`. Before each call, STS identity was verified as `arn:aws:sts::254234664925:assumed-role/GootipTerraformDeploy/gootip-deploy`; live code hash and configuration were checked against the adoption baseline and local ZIP; reserved concurrency was 5; `ListVersionsByFunction` showed only `$LATEST`; and `GetAlias(stable)` returned `ResourceNotFoundException`. Auth's pre-publication `RevisionId` was `66e61a43-9dd3-4652-8c5d-2eb42531c685`; its code hash was `/ckrvTYtqrcFFmvJrAdUgIYvIr5IJeNPD82etTu0M+0=`. Core's pre-publication `RevisionId` was `121de275-44ec-4dad-b615-d5a177f35d83`; its code hash was `tamAPDL1nn8RWVRLLMFzlVMSvqOmpPnUT7xLGmCuCOg=`. Both configurations matched the recorded baseline (Node.js 24, `dist/lambda.handler`, arm64, RDS CA layer v1, 512 MB, 30 seconds, exact execution roles, VPC/subnets/security groups, environment references, logging/tracing, and reserved concurrency). The local `lambda.zip` hashes matched their live `CodeSha256` values.

`PublishVersion` returned Auth version `1` and Core version `1`. Read-only checks of both qualified versions confirmed the expected code hashes and configuration matched `$LATEST`; version listings now contain only `$LATEST` and `1`. `GetAlias(stable)` remains `ResourceNotFoundException` for both functions. No code/configuration update, alias, permission, traffic shift, migration, integration change, or `active.json` write occurred.

Using the canonical inputs loaded by `.envrc`/`.env.aws-dev` plus `environments/dev.tfvars`, a new application plan was generated with Terraform 1.17.1: `artifacts/plans/spec-11-step-6-adoption-after-live-publication-20261203T175211Z.tfplan`, SHA-256 `32ef7c1471e1f4edacffe6532dcc4149b8a62a0ad34cf537a3103104218d6d52`. It has exactly 16 creates, 2 in-place updates, 0 deletes, 0 replacements, and no output changes. The aliases target Auth version `1` and Core version `1`; the 14 new Lambda permissions invoke only those `stable` aliases from the existing API's exact routes. The two in-place changes are only the existing Auth/Core API integration URIs; Terraform configuration references the respective aliases. The plan contains no Lambda code/configuration update, migration resource, or activation action. Application state remains lineage `f4031d9b-2183-c01e-38b7-9637ee7e7f07`, serial 106; planning made no state or AWS changes beyond the two authorized version publications. This plan was later applied under the subsequent explicit authorization below; treat it as consumed.


#### Step 6 completion, adopted baseline, and post-apply evidence

The exact saved plan above was applied with the verified `GootipTerraformDeploy` identity after rechecking its SHA-256, freshness, state, and the approved hashes of Auth/Core version `1`. Terraform reported 16 added, 2 changed, and 0 destroyed. Application state lineage remains `f4031d9b-2183-c01e-38b7-9637ee7e7f07`, serial `107`; state reads show both stable aliases target version `1` and both existing integration URIs now contain the respective `:stable` qualifier.

This is the initial adopted serving baseline, not candidate run `47122366694`:

| Service | Stable alias | Adopted function version | `CodeSha256` |
| --- | --- | --- | --- |
| Auth | `gootip-auth-dev:stable` | `1` | `/ckrvTYtqrcFFmvJrAdUgIYvIr5IJeNPD82etTu0M+0=` |
| Core | `gootip-core-dev:stable` | `1` | `tamAPDL1nn8RWVRLLMFzlVMSvqOmpPnUT7xLGmCuCOg=` |

Keep this adoption evidence immutable as the rollback baseline. It is not a
candidate release record and it does not make the candidate publisher's output
active. `releases/dev/active.json` was not written as part of step 6 and remains
untouched.

Read-only AWS verification found Auth alias policy statements `AllowHttpApiAuthRootStable`, `AllowHttpApiAuthProxyStable`, and `AllowHttpApiAuthDiscoveryStable` (3 total), plus 11 Core route statements. All grant `lambda:InvokeFunction` to `apigateway.amazonaws.com`, use exact API route source ARNs, and were read through each `:stable` qualifier. The `$default` stage has `AutoDeploy=true`; the Auth and Core HTTP API integrations are `AWS_PROXY`, payload format 2.0, and point to the corresponding stable alias invoke ARNs. Both aliases currently target version `1`.

Bounded read-only smoke checks against `https://nzdgsp46z3.execute-api.us-east-2.amazonaws.com` completed at `2026-12-03T18:00:52Z` (5 GET requests, no credentials and no application writes): `/api/health` returned 200 with `status=ok`; `/.well-known/openid-configuration` returned 200 with the expected issuer and JWKS URI; `/api/auth/jwks` returned 200 with one key; `/api/products` returned 200; and unauthenticated `GET /api/admin/products` returned the expected 401. All checks passed. No further versions were published, no migration ran, and the candidate was not activated; `active.json` remains untouched.

### Step 7 local design and authorization boundary

The manual private planning workflow has no GitHub Actions run in the repository
history as of this implementation pass. Its dispatch creates versioned private
S3 plan objects, so local work does not exercise or dispatch it. A separately
authorized plan-only run must verify that workflow's role assumption, saved-plan
upload, review record, sanitized summary, and exact-plan verifier before any
deployment workflow may rely on it. This is a deployment prerequisite.

The local implementation adds a manually dispatched release workflow restricted
to `main`, with one non-canceling concurrency lock across both approval waits.
It is not enabled for use yet: the private planning workflow has not been
exercised, the IAM plan below is awaiting approval, and no workflow was
dispatched. `prepare` and
`activate` are distinct plans and distinct `dev` Environment jobs/approvals.
`auth_stable_version` and `core_stable_version` now let phase plans pin aliases
to explicit published versions: a preparation plan can update package bytes
while retaining the baseline aliases; an activation plan can then change only
the selected alias targets. When unset, existing behavior continues to follow
the provider-published version. Preparation may update candidate API and
migration-runner packages/versions but must pin both serving aliases and
preserve routes/integrations. It then invokes
only the candidate migration runner versions through their `deployment` aliases:
Auth `validate`/review/`apply`/post-apply `validate`, and Core's corresponding
history-digest protocol. Require an empty pending set, matching commit and
manifest digests, coherent executed version and history response, and reconcile
uncertain invokes with `validate` before considering any retry. Any failure,
unknown result, or changed history blocks activation. No application service or
route is switched during preparation.

After the second approval, activation must revalidate migration history, apply
the exact unexpired activation plan, read back both stable aliases and API
integrations, then run bounded release smoke checks. Only after all those checks
pass may a separately tested promotion helper construct an `active_release`
record from the selected candidate plus verified function versions, exact S3
object VersionIds, migration manifests, activation plan digest, and smoke
evidence. Promotion must conditionally replace the exact `active.json` object
version observed before the release; a lost race or mismatched version stops
without retrying an unconditional write. An uploaded candidate is never
automatically considered this baseline or promoted active.

The proposed IAM correction in `bootstrap/cicd.tf` grants the CI deployment role
only `s3:PutObject` on
`arn:aws:s3:::gootip-deployment-artifacts-254234664925/releases/dev/active.json`;
it adds no delete or broader artifact access, and the publisher role remains
without that grant. The promotion helper is implemented but cannot write until
the dedicated IAM permission is approved and applied. The exact reviewed IAM
plan is prepared separately from the release implementation; see the handoff
for its filename and hash. No workflow dispatch, IAM apply, migration,
activation, or `active.json` write was performed in this pass.

### Step 6 adoption plan detail

The saved plan changes only the following resources:

| Action | Resource | Purpose |
| --- | --- | --- |
| Create | `aws_lambda_alias.gootip_auth_stable[0]` | Point Auth's `stable` alias at the immutable version published from the current live ZIP/configuration. |
| Create | `aws_lambda_alias.gootip_core_stable[0]` | Same for Core. |
| Create | `aws_lambda_permission.auth_stable_root[0]` | Allow the existing API's Auth root route to invoke only the qualified Auth alias. |
| Create | `aws_lambda_permission.auth_stable_proxy[0]` | Alias-qualified permission for Auth proxy routes. |
| Create | `aws_lambda_permission.auth_stable_discovery[0]` | Alias-qualified permission for the OIDC discovery route. |
| Create | `aws_lambda_permission.core_route_stable["GET /api/admin/products"]` | Alias-qualified permission for this existing Core route. |
| Create | `aws_lambda_permission.core_route_stable["GET /api/admin/products/{id}"]` | Alias-qualified permission for this existing Core route. |
| Create | `aws_lambda_permission.core_route_stable["GET /api/categories"]` | Alias-qualified permission for this existing Core route. |
| Create | `aws_lambda_permission.core_route_stable["GET /api/categories/{id}"]` | Alias-qualified permission for this existing Core route. |
| Create | `aws_lambda_permission.core_route_stable["GET /api/health"]` | Alias-qualified permission for this existing Core route. |
| Create | `aws_lambda_permission.core_route_stable["GET /api/products"]` | Alias-qualified permission for this existing Core route. |
| Create | `aws_lambda_permission.core_route_stable["GET /api/products/{id}"]` | Alias-qualified permission for this existing Core route. |
| Create | `aws_lambda_permission.core_route_stable["PATCH /api/admin/products/{id}"]` | Alias-qualified permission for this existing Core route. |
| Create | `aws_lambda_permission.core_route_stable["PATCH /api/categories/{id}"]` | Alias-qualified permission for this existing Core route. |
| Create | `aws_lambda_permission.core_route_stable["POST /api/admin/products"]` | Alias-qualified permission for this existing Core route. |
| Create | `aws_lambda_permission.core_route_stable["POST /api/categories"]` | Alias-qualified permission for this existing Core route. |
| Update in place | `aws_lambda_function.gootip_auth[0]` | Set `publish = true`; publish an immutable version. The only planned fields are `publish` and provider-computed version/qualified ARN values. |
| Update in place | `aws_lambda_function.gootip_core[0]` | Same for Core. |
| Update in place | `aws_apigatewayv2_integration.auth[0]` | Change only `integration_uri` from the unqualified Auth function to its `stable` alias. |
| Update in place | `aws_apigatewayv2_integration.core[0]` | Change only `integration_uri` to Core's `stable` alias. |

The dependency order is explicit: each Lambda publishes first; each alias references that published version; each qualified permission references its alias; and each integration has `depends_on` for all of its new alias permissions. Therefore Terraform cannot switch either integration until the corresponding alias and scoped invoke grants exist. Existing unqualified permissions are intentionally retained during this transition, preventing a permission gap for the currently serving integration. API ID/origin, routes, JWT authorizer, and route authorization settings have no planned changes.

Live code/configuration comparison:

| Function | Live `$LATEST` `CodeSha256` | Same digest in candidate API artifact and saved plan | Planned runtime/configuration delta |
| --- | --- | --- | --- |
| Auth | `/ckrvTYtqrcFFmvJrAdUgIYvIr5IJeNPD82etTu0M+0=` | Yes | None; only publication/version metadata changes. |
| Core | `tamAPDL1nn8RWVRLLMFzlVMSvqOmpPnUT7xLGmCuCOg=` | Yes | None; only publication/version metadata changes. |

The plan was made from exact ZIP downloads whose bytes were checked against each live `CodeSha256`; its before/after `code_sha256` values are identical. The published candidate remains excluded as a release bundle because its Core migration artifact is not the deployed migration code, and this adoption does not authorize migration work.

Trivy scope comparison for the required `Infrastructure` check:

- The CI-pinned tool is Trivy 0.76.2 and the exact command is `trivy config --exit-code 1 .`.
- I ran that same version and command against clean source archives of base `main` (`e3b60806d9a1488cd0028381a404dc80610f9a38`) and the PR merge ref (`f227d72a4306563a36c94dc3e515cf71c0447e2f`) with the same Trivy bundle digest. Both returned exit 0 and zero misconfigurations. This shows no Trivy regression in the PR and no baseline finding that fails this source scan.
- The earlier local report was a scope/version mismatch: it used Trivy 0.76.0 against the working directory, which contained an ignored full Terraform plan JSON. Trivy treated that JSON as a `terraformplan-snapshot`; its materialized snapshot no longer carries the source HCL's inline ignores and emitted findings for snapshot resources. Those snapshot findings are not present in the clean checkout used by CI and are not evidence that the required check fails.
- The snapshot-only report contained: AWS-0132 HIGH (SSE-S3 rather than CMK on artifact/state buckets), AWS-0342 MEDIUM (scoped PassRole), AWS-0066 LOW (Lambda tracing disabled), AWS-0017 LOW (log-group CMK), AWS-0077 MEDIUM (one-day RDS backups), AWS-0089 LOW (bucket access logging), AWS-0095 HIGH (unencrypted alarm SNS topic), AWS-0133 LOW (Performance Insights disabled), AWS-0176 MEDIUM (RDS IAM auth disabled), AWS-0178 MEDIUM (VPC Flow Logs), and AWS-0098 LOW (AWS-managed Secrets Manager key). These describe baseline resources materialized from the plan, but do not affect the required source scan.
- Existing source exceptions remain narrow and documented at the resource blocks: AWS-0095 on the operational alarm topic, AWS-0017 on the named log groups, AWS-0089/AWS-0132 on the deployment artifact bucket, AWS-0178 on the dev VPC, AWS-0077/AWS-0133/AWS-0176 on the dev RDS instance, and AWS-0342 on exact PassRole statements. The PR adds no Trivy ignore or exception.

## Scope

- Run credential-free GitHub Actions checks on pull requests and pushes to `main`. Reuse the repository's commands and disposable PostgreSQL test setup.
- Add manual, trusted AWS dev planning and releases with OIDC, private saved plans and versioned S3 artifacts, separate approval for each apply, and migration results verified before activation.
- Adopt stable Auth and Core aliases for the existing API. Keep unchanged services on their active release and retain a verified rollback target.
- Add short-lived private plan cleanup, bounded smoke checks, and deployment recovery instructions.
- Outside this release are staging/production, frontend hosting, first-time infrastructure or database bootstrap, automated credential rotation, destructive schema changes, and automated deletion of Lambda versions or release artifacts.

## Implementation boundaries

| Path                                                          | Responsibility                                                                                                   |
| ------------------------------------------------------------- | ---------------------------------------------------------------------------------------------------------------- |
| `.github/workflows/ci.yml`                                    | Credential-free checks with stable check names                                                                   |
| `.github/workflows/terraform-plan.yml`                        | Manual private plan and sanitized review summary                                                                 |
| `.github/workflows/deploy-dev.yml`                            | Serialized release, preparation approval, migrations, activation approval, smoke checks                          |
| `.github/workflows/deployment-cleanup.yml`                    | Remove private plan objects, including abandoned versions                                                        |
| `gootip-infra/bootstrap/cicd.tf`                              | Bootstrap-owned OIDC provider and scoped CI roles                                                                |
| `gootip-infra/artifacts.tf`                                   | Private storage for plans and exact release artifacts                                                            |
| `gootip-infra/lambda.tf`, `api-gateway.tf` and related inputs | Versioned release inputs, stable aliases, qualified invocation, phase invariants                                 |
| Existing package and infrastructure scripts                   | Build, package, validate, and test using current commands. Add helpers only for workflow behavior missing today. |
| `README.md`, `gootip-infra/README.md`                         | Local checks and dev plan, deploy, retention, and recovery instructions                                          |

### Toolchains and CI matrix

Start from the tool setup and saved-plan pattern exercised by the Bot Telegram workflow. Use the following baseline from the first Gootip workflow.

| Component                  | Initial value  | Configuration                                                                                                                       |
| -------------------------- | -------------- | ----------------------------------------------------------------------------------------------------------------------------------- |
| GitHub-hosted Linux runner | `ubuntu-26.04` | Set `runs-on` explicitly. Use `ubuntu-26.04-arm` for any Lambda packaging or verification that executes target-native dependencies. |
| Node.js                    | `24.22.1`      | Set `node-version-file: .nvmrc` for CI and release builds.                                                                          |
| pnpm                       | `12.14.0`      | Read the exact `packageManager` pin from the relevant project's `package.json`. Keep Auth, Core, and Front on the same version.     |
| Terraform CLI              | `1.17.1`       | Set `terraform_version: 1.17.1` and `terraform_wrapper: false`. Use the same CLI for validation, plan, and apply.                   |
| TFLint                     | `0.64.0`       | Match the local verification baseline.                                                                                              |
| Trivy                      | `0.76.0`       | Match the local configuration-scanner baseline.                                                                                     |

Reuse the reference workflow's setup Actions at these full commit SHAs.

| Action                      | Release  | Commit SHA                                 |
| --------------------------- | -------- | ------------------------------------------ |
| `actions/checkout`          | `v7.0.1` | `3d3c42e5aac5ba805825da76410c181273ba90b1` |
| `pnpm/action-setup`         | `v6.1.0` | `ea17c68df8912ef543352723c149a84f56e3d413` |
| `actions/setup-node`        | `v7.1.0` | `949feb2413d6458794dcd2491c4babbbce0c15c1` |
| `hashicorp/setup-terraform` | `v4.0.1` | `dfe3c3f87815947d99a8997f908cb6525fc44e9e` |

Check out the CI event revision or the authorized release SHA with `persist-credentials: false`. Start with `permissions: contents: read` and grant OIDC permissions only to the jobs listed in the permission matrix. Keep additional Actions pinned to reviewed full commit SHAs.

Set up pnpm before Node so `actions/setup-node` can restore the pnpm store. For each Node project job, set `package_json_file` to that project's manifest and `cache-dependency-path` to its repo-relative `pnpm-lock.yaml` with `cache: pnpm`. Run `pnpm install --frozen-lockfile` explicitly from each project directory, including on a cache hit. A shared job can key its store cache on the separate lockfiles it uses and read the common pnpm pin from one of those projects. Check that all three manifests agree on the pnpm pin.

Initialize both Terraform roots with `terraform init -backend=false -input=false -lockfile=readonly` before the existing infrastructure verification scripts. Use their shared offline evaluator for fixture plans. Trusted cloud jobs initialize the canonical AWS backend described below with `-input=false -lockfile=readonly`. Each deployment apply consumes the exact reviewed saved plan by filename. Advance tool or provider pins through reviewed changes.

| Project        | Required credential-free checks                                                                                                                                           |
| -------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Auth           | Frozen install, lint, format check, typecheck, existing tests, build, API and migration ZIPs                                                                              |
| Core           | Frozen install, lint, format check, typecheck, existing unit and integration tests, build, API and migration ZIPs                                                         |
| Frontend       | Frozen install, lint, format check, `pnpm exec tsc --noEmit`, and Next.js build. Its current package has no test script.                                                  |
| DB-config      | Existing Ruff, pytest, build, and ZIP checks with Python 3.13 and the committed `uv.lock`                                                                                 |
| Infrastructure | `gootip-infra/scripts/verify_full.sh`, TFLint, and pinned Trivy configuration scanning. The full script already runs the fast cycle and shares offline Terraform renders. |

Use the existing SPEC 13 Compose service on a disposable PostgreSQL 18 instance with ephemeral fixture credentials. Run `gootip-infra/scripts/local_postgres.sh bootstrap` and then `integration` in the same job. Run the database suites serially as designed and keep their existing fixture guards. CI runs the full project matrix initially so shared changes receive coverage without a path-filter dependency map. Deployment uses the last active release to identify changed service inputs.

### OIDC and permission matrix

Use `aud = sts.amazonaws.com` and exact repository-scoped subject conditions supported by GitHub and AWS. Do not rely on arbitrary OIDC claims that AWS IAM cannot evaluate. Workflow inputs cannot supply another role ARN, repository, account, state key, or environment.

| Principal                                         | Trust and allowed access                                                                                                                                                                                                | Exclusions                                                                                                                           |
| ------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------ |
| CI planning role                                  | Trusted workflow on `main`; application-state read and scoped lock operations; provider reads required by this Terraform root; private plan write/read                                                                  | No apply permissions, secret-value reads, bootstrap-state access, Lambda invocation, or release publication                          |
| CI release-publishing role                        | Trusted `main` build job; writes to the dev release namespace and reads needed to verify its uploads                                                                                                                    | No Terraform apply, secret-value reads, administrative invocation, or unrelated bucket access                                        |
| CI deployment role                                | Subject bound to the `dev` Environment; reviewed apply jobs; application-state writes and locks; scoped resource-management, exact execution-role passing, and exact qualified Auth/Core deployment-executor invocation | No ordinary master-secret retrieval, direct database credentials, arbitrary role passing, or automatic `lambda_db_config` invocation |
| CI cleanup role                                   | Trusted maintenance workflow on `main`; scoped private-plan object versions only                                                                                                                                        | No apply, secret retrieval, alias modification, state deletion, or administrative invocation                                         |
| Human bootstrap operator (`GootipBootstrapAdmin`) | Existing SPEC 02.1 MFA-protected control-plane access                                                                                                                                                                   | Creates or updates OIDC and CI roles through the bootstrap root; never replaced or assumed by an ordinary workflow                   |

The four CI identities are distinct SPEC 11 OIDC roles, not aliases for the human `GootipTerraformDeploy` role. Their exact names and ARNs are bootstrap outputs and cannot be supplied by workflow inputs. No CI role can create or mutate the OIDC provider; create, update, tag, attach policies to, or change trust for any bootstrap, human, or CI role; or pass any bootstrap, human, or CI role. Exact application runtime-role passing remains subject to the SPEC 02.1 boundary and allowlist.

Roles do not store `AWS_ACCESS_KEY_ID` or `AWS_SECRET_ACCESS_KEY` in GitHub. Grant `id-token: write` only to jobs that actually assume a role. Default `GITHUB_TOKEN` permissions to read-only and expand them only for a documented job need. Disable checkout credential persistence where it is unnecessary.

The `dev` Environment uses `matiasalbarenque` as Required Reviewer, disables Prevent self-review, and allows only `main`. OIDC environment subjects do not themselves encode a branch; the Environment's branch restriction is part of the enforced control. Record settings and verify them through a real approval exercise. Protect workflow, IAM, and migration changes through repository review controls without assuming a second developer exists.

Plan code is reviewed code. Terraform providers, data sources, and build hooks are not automatically safe just because the command is called `plan`. Initial AWS workflows run only an explicitly selected full SHA reachable from authorized `main`, with trusted workflow definitions. Fork PR code is never checked out and executed in an AWS-credentialed job. Do not use `pull_request_target` to bypass this rule. Verify Required Reviewers on the actual repository before enabling applies.

### Backend and environment contract

Preserve the SPEC 02.1 backend contract: `gootip-terraform-state-<ACCOUNT_ID>` with application key `gootip/dev/terraform.tfstate` and bootstrap key `bootstrap/terraform.tfstate`. SPEC 02.1 owns versioning, SSE-S3 encryption, public-access blocking, TLS, separate bootstrap state, native S3 lockfiles, and account guards. Application teardown must not own or remove the state bucket.

Retain the SPEC 02.1 account and environment checks for both provider and backend. Scope state-object access separately from `.tflock` read/write/delete. The plan role's lock access is not permission to mutate application state. Never pass secret values to Terraform or fetch Secrets Manager values through Terraform data sources.

GitHub workflows consume the SPEC 02.1 canonical backend templates and generated account/key contract using OIDC-provided environment credentials, not local AWS profiles. Before `terraform init`, each workflow verifies its STS account and expected role, backend `allowed_account_ids`, canonical bucket/key, Region, and bucket owner. Workflow inputs cannot override the bucket, key, account, role ARN, or backend location, and CI backend configuration must not contain a `profile` setting.

Use non-sensitive dev configuration for region, account, role ARNs, secret references, and backend location. Adapt the current backend rendering for OIDC credentials while keeping its local MFA/profile entry point and canonical account, key, and lock checks.

### Release artifacts and manifest

Use the existing Auth/Core `build:lambda`, `lambda:zip`, `build:migration-lambda`, and `migration-lambda:zip` scripts. Keep the API and runner handlers and their ZIPs separate. Read Auth's committed SQL manifest and Core's packaged TypeORM manifest through their respective contracts. Reuse prior artifact or generation evidence while the inputs it covers are unchanged. Add only missing pipeline checks for ZIP entries, native compatibility, hashes, and size including layers. Keep the 250 MB uncompressed limit and use S3 for workflow releases at every ZIP size.

Record the reviewed SHA, workflow run, target account/region/environment, toolchain and lockfile identity, and per-service input fingerprint, versioned S3 object reference, ZIP hash, function version when published, and migration manifest digest. Capture the previous verified active release for rollback. Store content-addressed ZIPs under `releases/dev/<commit>/<service>/<sha256>/` in private, encrypted, TLS-only storage. Verify existing bytes before reusing an object. Keep the active artifact and alias for unchanged service inputs even when the repository SHA changes.

The artifact verifier writes a `candidate_release` JSON record; it is not an active release and may have a null AWS account, workflow run, S3 object version, or function version before publication. The active pointer is `releases/dev/active.json` in the private artifact bucket. Its `active_release` record retains the candidate's commit, workflow, target, toolchain/configuration identities, service fingerprints and artifact digests, and RDS CA layer identity, then fills each exact S3 version ID and published Auth/Core function version. The verifier accepts this pointer only after its schema and versioned object identities validate. Promotion of the pointer occurs only after successful activation and alias verification; it is not currently automated.

For workflow releases, pass the exact S3 object version and code hash to Terraform. Retain existing local ZIP inputs for the manual path. Account for every enabled artifact that Terraform reads during a real plan, including the DB-config ZIP and the RDS CA layer ZIP and checksum where enabled. Reuse their approved inputs and existing verification. Ordinary releases must preserve them. Compare existing input bytes and configuration against the active release before applying.

### Private plan record

Store binary plans, complete machine-readable plans, and private review material under a separate private plan namespace with access and retention distinct from ordinary release artifacts. Never upload them through public GitHub Actions artifacts or paste them into PR comments.

| Field                                                               | Required binding                                                     |
| ------------------------------------------------------------------- | -------------------------------------------------------------------- |
| `plan_id`, `phase`, `created_at`, `expires_at`                      | Unique preparation/activation plan; maximum validity 24 hours        |
| `commit_sha`, `environment`, `aws_account_id`, `region`             | Exact authorized deployment identity                                 |
| `terraform_version`, `provider_lock_sha256`, `configuration_sha256` | Planning/applying configuration and tool identity                    |
| `release_manifest_sha256`, `artifact_sha256`                        | Exact verified release inputs                                        |
| `plan_sha256`, `object_key`, `object_version`                       | Exact private saved plan location and bytes                          |
| `summary_sha256`, `sensitive_changes`, `destructive_changes`        | Reviewed summary and flagged change categories                       |
| `approval_reference`                                                | Environment approval/run identity associated with applying this plan |

Reviewer instructions must provide authorized private access to the full plan. Public job summaries show only an allowlisted status, resource-action counts, plan identity/digest, and approval instructions. Do not print raw `terraform show`, full JSON, state, environment dumps, or unfiltered errors to public logs. Capture tool output privately and publish sanitized diagnostics.

Treat deletes and replacements as destructive. Also flag sensitive in-place changes, including IAM/trust expansion, public networking, backend protection, RDS upgrades, administrative code, or loss of backup controls. Require an explicit documented authorization tied to the plan digest; an ordinary approval is not implicit permission for an unexpected destructive change.

Apply downloads and verifies the exact saved plan and original inputs. An expired plan, changed artifact, checksum mismatch, changed commit/configuration, or stale state stops the job. Never recover by regenerating and applying a different plan without new review. Terraform's state locking and stale-plan rejection remain authoritative.

### Terraform ownership and activation protocol

Terraform owns Lambda code, configuration, versions, aliases, and API integrations. Step 6 adopted the currently serving Auth and Core code as immutable version `1`, verified each digest, and switched the existing integrations in place to their stable aliases with qualified invocation permissions. Preserve the shared API origin, explicit routes, and JWT authorizer. These exact versions are the initial adopted rollback baseline; they are not automatically an `active.json` release.

Use `prepare` and `activate` inputs to separate migration preparation from application activation. Preparation pins the active code, configuration, versions, and routes. It can publish a candidate runner when required. Each migration must leave the serving release compatible during the approval wait and if activation is interrupted. Ordinary release plans preserve runtime identities, private networking, database protection, and administrative code. Terraform owns alias changes, including rollback.

Use each existing runner's qualified invocation contract. Auth follows SPEC 04 and excludes the baseline alias. Core follows Core SPEC 06 and uses its exact `deployment` alias. Verify the qualifier points to the recorded candidate version and check the executed version and returned manifest/history fields. Use each service's own `validate` and `apply` payloads. Retain database advisory locks and serialize dev workflow runs across approval waits with `cancel-in-progress: false`. Coordinate with manual operators to avoid concurrent deployments, rotations, bootstrap, or migrations.

Required migrations must complete and have valid history before activation is planned. A Lambda `FunctionError`, manifest or version mismatch, invalid response, or unknown result blocks activation. Revalidate current history after activation approval and before applying. Reconcile an uncertain result with the same verified runner before retrying. Code rollback moves an alias to a compatible prior version through a reviewed plan. Database history, passwords, and signing state follow their own recovery procedures.

Record observed alias targets separately from smoke-test status. If activation succeeds but verification or record publication is interrupted, reconcile Terraform state, alias targets, and migration history before the next release. Use dedicated dev test credentials in the protected smoke job and keep credentials, tokens, and test data out of logs and artifacts.

## Implementation plan

### A. Credential-free CI

1. Add CI for pull requests and pushes to `main` using the pinned toolchain. Run existing checks and the shared disposable PostgreSQL integration path. Verify a fork PR, a cold-cache install, and that a failed required check fails the workflow.
2. Wire the existing Auth/Core artifact scripts into CI and release builds. Verify the four ZIPs, hashes, manifests, architecture where relevant, and Lambda size limits. Define the active-release record and compare affected service inputs against it.

### B. Authorized AWS setup

3. Resolve or reconcile the current offline IAM guardrail failures. Verify GitHub reviewer support and settings, implement and test the four narrowly scoped OIDC roles and permissions, then provision them only through the reviewed bootstrap root. Reuse existing backend and IAM boundaries and verify denied trust and privilege escalation paths.
4. Add private release and plan storage under the application root through the reviewed operator path. Verify TLS, public-access denial, encryption, versioning, and role-scoped object access. Keep the Terraform state bucket independent.
5. Add manual planning on reviewed `main` using the canonical backend and existing account guards. Verify a private saved plan, sanitized summary, sensitive and destructive change handling, and exact-plan verification before apply.

### C. Migration-gated release

6. **Complete.** Adopt the live Auth and Core releases into stable aliases through a separately reviewed Terraform transition. Verify the unchanged API origin, route and authorizer behavior, and adopted versions.
7. Add the serialized manual release workflow. Run checks and builds before cloud jobs, publish the exact artifacts for the reviewed SHA, and confirm that unchanged services keep their active inputs. Do not depend on `terraform-plan.yml` until its plan-only workflow has been separately exercised and its private review path verified.
8. Generate the preparation plan and apply its exact file after the first `dev` approval. Prove preparation leaves both serving releases and routes intact and that migration prerequisites still hold. Stop on missing bootstrap prerequisites.
9. Validate or apply required migrations through the corresponding qualified runner and verify the recorded version, manifest, and history. Block activation on a failed or unresolved outcome.
10. **Complete for the reviewed candidate.** Generate the activation plan and require a fresh `dev` approval. Revalidate the migration result and apply the saved plan. Verify the active aliases and run bounded smoke checks against the existing API. Cover JWKS, database-backed Auth, a public Core catalog read, an authorized protected Core operation using disposable data, and denial of an unauthorized write.

### D. Retention and recovery

11. **Complete for the documented dev retention policy.** Remove consumed plans promptly and sweep abandoned plan object versions within 24 hours with the plan-only cleanup role. Monitor overdue cleanup and retain sanitized reports for 30 days. Keep active, alias-referenced, and at least one previous stable release with its artifacts. Document operator-reviewed pruning of older releases and Lambda versions after checking references, state ownership, and S3 object versions.
12. **Complete for bounded dev acceptance.** Exercise the two independent approval gates once on a reviewed dev release. Test failure, cancellation, stale-plan, and rollback paths with offline or non-mutating fixtures where possible. Record bounded live evidence for the actual release and complete the recovery runbook. Reuse the existing dev budget and alerts. Check current credits, expiry, and the incremental storage, workflow, and migration cost before enabling routine use.

## Acceptance criteria

### CI

- [x] PRs and `main` pushes run the pinned credential-free checks, including the shared PostgreSQL fixtures and both Terraform roots. Failures block the required check.
- [x] Each Node project installs from its frozen lockfile even on a cache hit. Node comes from `.nvmrc` and pnpm pins agree across projects.
- [x] The four release ZIPs pass layout, reproducibility, architecture, size, and digest checks. Migration manifests retain their service-specific validation.

### AWS and approval

- [x] Offline IAM guardrails are clear before AWS workflow enablement. Bootstrap owns OIDC trust and roles. CI jobs cannot alter that trust, broaden PassRole, read AWS secret values, trigger administrative bootstrap or rotation, or execute untrusted PR code with AWS credentials.
- [x] Trusted workflows consume the existing account, region, and state contract using OIDC. The plan role cannot apply. The cleanup role can remove private plans only.
- [x] Dev deploys only by manual dispatch on trusted `main`. Each apply uses the same Terraform version and exact saved file reviewed for its phase. A real workflow exercise demonstrates two separate approvals.
- [x] Review material remains private. Public summaries and failure output are sanitized. Mismatched, stale, expired, unexpected, or sensitive plans stop pending the required review.

### Release and operation

- [x] Step 6 adoption preserves the existing API and routes traffic through Terraform-owned stable aliases. Preparation must leave the serving code and configuration intact.
- [x] Qualified Auth/Core migrations use their own protocol and verified artifact/history identities. Failure or uncertainty prevents activation, including after the approval wait. Unchanged services retain their releases.
- [x] The dev smoke checks pass against the recorded release and preserve existing authorization, runtime hardening, and aggregate connection headroom.
- [x] Consumed plans are removed and abandoned plans use the documented 24-hour age policy with best-effort hourly sweeping. Sanitized reports are retained for 30 days and rollback inputs are preserved. Recovery covers failed migration, smoke failure, and cancellation without automatic SQL rollback; this is not a hard physical-deletion SLA.
- [x] Existing budget, credit expiry and account constraints are reviewed for bounded manual dev use, with the aggregate-forecast and unmeasured incremental/runner-cost limits explicitly retained above; numerical $10 budget fit is not asserted.

## Decisions

- Use the complete project check matrix initially. Add path filtering only if measured CI cost or time warrants it. Keep service-level release comparison to avoid unnecessary deploys.
- Reuse the existing local scripts, package builders, migration executors, backend, and operational evidence. Make CI responsible for orchestration, artifact identity, and release checks.
- Use the current deployed API as the alias-adoption baseline. Preserve private plan review, one approval per apply, and independent migration verification.
- Automate private plan expiry. Keep release and Lambda-version pruning operator-reviewed until retention volume justifies dedicated automation. Preserve protected rollback inputs.

## References

- [AWS OIDC in GitHub Actions](https://docs.github.com/en/actions/how-tos/secure-your-work/security-harden-deployments/oidc-in-aws).
- [GitHub deployment environments and protection rules](https://docs.github.com/en/actions/reference/workflows-and-actions/deployments-and-environments).
- [Terraform saved plans](https://developer.hashicorp.com/terraform/cli/commands/plan).
- [Terraform S3 backend](https://developer.hashicorp.com/terraform/language/backend/s3).
- [AWS Lambda aliases](https://docs.aws.amazon.com/lambda/latest/dg/configuration-aliases.html).
- [AWS Lambda versions](https://docs.aws.amazon.com/lambda/latest/dg/configuration-versions.html).
