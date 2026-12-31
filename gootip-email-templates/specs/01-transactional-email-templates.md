# SPEC 01 — Build and publish transactional email templates

> **Status:** Draft
> **Depends on:** [Infra SPEC 11](../../gootip-infra/specs/11-cicd-aws-deployment.md) and [Infra SPEC 18](../../gootip-infra/specs/18-local-floci-aws-emulator.md).
> **Date:** 2026-12-30
> **Objective:** Create a shared Maizzle package that builds reusable Gootip email templates and publishes them to Amazon SES.

## Scope

**In**

- Create `gootip-email-templates` as a build-only package with a pinned Maizzle version, its own pnpm lockfile, and local preview and build commands. Use a reusable layout for Gootip branding, typography, and the footer.
- Create the first template, `cms-sign-in-code`, with subject `Your Gootip sign-in code`. Include the code in the body, its five-minute lifetime, and an instruction to ignore the message if the recipient did not initiate sign-in. Generate HTML and plain text and preserve the SES placeholder in both.
- Use the existing GitHub Actions workflows to build and verify the template artifact from a frozen lockfile. Register the reviewed artifact in SES v2 in the target region during dev deployment. Verify that SES renders the registered template with synthetic data.
- Use local Floci to register and render the same template artifact during integration testing. Preview layout changes with synthetic data only.

**Out of scope**

- Recipient selection, authentication, OTP generation, queue routing, and email delivery workers. [CMS SPEC 06](../../gootip-front-cms/specs/06-cms-otp-email-delivery.md) defines the first consumer.
- Bounce and complaint processing, public launch, and production SES activation.
- Additional templates and a shared `gootip-notifications` runtime. A future notifications spec can cover terms and conditions notices, push notifications, and general email delivery, with notification state in Core-owned tables in the `core` schema. Email notifications can reuse the templates published by this package.

## Data model

| Artifact or setting           | Contract                                                                                                                                                                                                |
| ----------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `emails/cms-sign-in-code.vue` | Maizzle source for the OTP email. Reuses the Gootip layout and emits a literal `{{otp}}` placeholder for SES.                                                                                           |
| `dist/cms-sign-in-code.json`  | Generated deployment artifact using SES v2's `TemplateName` and `TemplateContent` fields. Contains the subject, HTML, and text.                                                                         |
| `cms-sign-in-code`            | Regional SES stored template name. Both bodies expect `TemplateData.otp` as a six-digit string, including codes with leading zeros. Preview values are synthetic and stay out of the deployed artifact. |

## Implementation plan

1. Add the package manifest, lockfile, Maizzle configuration, and reusable layout in `gootip-email-templates`. Add the OTP template and a local preview. Use Maizzle's `Raw` component where needed to preserve the literal placeholder.
2. Build a deterministic SES template artifact with both body variants. Add a focused check for the expected subject, placeholder, and expiry guidance. Validate the artifact twice from the same inputs as part of the existing release verification. Include the generated artifact in the reviewed release inputs.
3. Register the generated template in Floci using the local endpoint. Exercise `TestRenderEmailTemplate` with synthetic replacement data and check both MIME parts, including a code with a leading zero.
4. Add SES v2 template publication to the reviewed AWS dev deployment workflow. Use a deployment identity with scoped publication permissions. Verify a synthetic render after publication and document the template name, region, artifact source, and update procedure for downstream consumers.

## Acceptance criteria

- [ ] A frozen install builds the same artifact from the same source. Maizzle and its preview start from `gootip-email-templates`.
- [ ] The OTP email preview uses the shared layout and synthetic data. The deployed artifact contains the expected subject, HTML, text, and literal placeholder. The subject contains no code.
- [ ] Floci registers the artifact and renders the synthetic code with its leading zero preserved in both body variants.
- [ ] The reviewed AWS dev deployment registers the same built artifact and validates a synthetic SES render. Publication works independently of the CMS OTP worker.
- [ ] The README in `gootip-email-templates` documents local preview, the artifact contract, and how to add another template using the shared layout.

## Decisions

- Keep template authoring and release artifacts in a shared package. Auth consumes the stored template by name and owns the OTP delivery logic.
- Use Maizzle at build time and SES v2 for the final render. CI builds and validates the artifact. The reviewed deployment owns remote publication.
- Preserve compatibility with active consumers when updating a template under the same name. Publish a new name before switching a consumer to an incompatible variable contract.

## Risks

| Risk                                                            | Mitigation                                                                                             |
| --------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------ |
| Vue or an HTML transformer resolves a placeholder at build time | Test the literal placeholder in both generated bodies and the substituted value through SES rendering. |
| Template updates break an active consumer                       | Verify the published artifact with synthetic data and preserve or version the variable contract.       |

## References

- [Maizzle build setup](https://maizzle.com/docs/installation/manual)
- [Maizzle raw placeholders](https://maizzle.com/docs/components/raw)
- [Amazon SES v2 stored templates](https://docs.aws.amazon.com/ses/latest/dg/send-personalized-email-api.html)
- [Amazon SES v2 test render](https://docs.aws.amazon.com/ses/latest/APIReference-V2/API_TestRenderEmailTemplate.html)
