# SPEC 01 — Build and publish transactional email templates

> **Status:** Implemented
> **Depends on:** [Infra SPEC 11](../../gootip-infra/specs/11-cicd-aws-deployment.md) and [Infra SPEC 18](../../gootip-infra/specs/18-local-floci-aws-emulator.md).
> **Date:** 2026-12-30
> **Objective:** Create a shared Maizzle package that builds reusable Gootip email templates and publishes them to Amazon SES.

## Scope

**In**

- Create `gootip-email-templates` as a build-only package with a pinned Maizzle version, its own pnpm lockfile, and local preview and build commands. Organize email entry points by domain and share the Gootip layout across domains.
- Create the first template, `cms-sign-in-code`, with subject `Your Gootip sign-in code`. Include the code in the body, its five-minute lifetime, and an instruction to ignore the message if the recipient did not initiate sign-in. Generate HTML and plain text and preserve the SES placeholder in both.
- Use the existing GitHub Actions workflows to build and verify the template artifact from a frozen lockfile. Register the reviewed artifact in SES v2 in the target region during dev deployment. Verify that SES renders the registered template with synthetic data.
- Use local Floci to register and render the same template artifact during integration testing. Preview layout changes with synthetic data only.

**Out of scope**

- Recipient selection, authentication, OTP generation, queue routing, and email delivery workers. [CMS SPEC 06](../../gootip-front-cms/specs/06-cms-otp-email-delivery.md) defines the first consumer.
- Bounce and complaint processing, public launch, and production SES activation.
- Additional templates and a shared `gootip-notifications` runtime. A future notifications spec can cover terms and conditions notices, push notifications, and general email delivery, with notification state in Core-owned tables in the `core` schema. Future Notifications emails use their own entry points and can reuse this package's shared layout and components.

## Template structure

Paths are relative to `gootip-email-templates`.

```text
src/
  emails/
    auth/
      cms-sign-in-code.vue
    notifications/                 (future)
  components/
    layout/
      gootip-email-layout.vue
  modules/
    auth/                          (when an Auth component needs reuse)
    notifications/                 (future, when needed)
```

Follow the CMS convention of composing entry points from shared components and keeping domain-specific components in feature modules. Put every email entry point in its own domain under `src/emails/`. Use kebab-case file and directory names and PascalCase Vue component names.

`GootipEmailLayout` owns the shared branding, typography, and footer. Compose it with Maizzle's email primitives and expose a Vue slot for the message body. Keep the sign-in copy, expiry guidance, and SES placeholder in the Auth template. Import custom Vue components explicitly. Auth and Notifications can both import shared components from `src/components/`. Each domain can import its own modules, and shared components have no domain dependencies.

Configure Maizzle's `content` to discover email entry points under `src/emails/auth/`. Extend discovery to `src/emails/notifications/` when the first Notifications template is added. Keep `src/components/` and `src/modules/` outside template discovery so they render only through the emails that compose them.

## Data model

| Artifact or setting | Contract |
| --- | --- |
| `src/emails/auth/cms-sign-in-code.vue` | Auth's Maizzle entry point for the OTP email. Composes the shared layout and emits a literal `{{otp}}` placeholder for SES. |
| `dist/auth/cms-sign-in-code.json` | Generated deployment artifact using SES v2's `TemplateName` and `TemplateContent` fields. Contains the subject, HTML, and text. |
| `cms-sign-in-code` | Regional SES stored template name. Both bodies expect `TemplateData.otp` as a six-digit string, including codes with leading zeros. Preview values are synthetic and stay out of the deployed artifact. |

## Implementation plan

1. Add the package manifest, lockfile, and Maizzle configuration. Create `src/components/layout/gootip-email-layout.vue` and compose it in `src/emails/auth/cms-sign-in-code.vue`. Add a local preview and use Maizzle's `Raw` component where needed to preserve the literal placeholder.
2. Build the deterministic SES artifact at `dist/auth/cms-sign-in-code.json` with both body variants. Add a focused check for the expected subject, placeholder, and expiry guidance. Validate the artifact twice from the same inputs as part of the existing release verification. Include the generated artifact in the reviewed release inputs.
3. Register the generated template in Floci using the local endpoint. Exercise `TestRenderEmailTemplate` with synthetic replacement data and check both MIME parts, including a code with a leading zero.
4. Add SES v2 template publication to the reviewed AWS dev deployment workflow. Use a deployment identity with scoped publication permissions. Verify a synthetic render after publication and document the template name, region, artifact source, and update procedure for downstream consumers.

## Acceptance criteria

- [x] A frozen install builds the same artifact from the same source. Maizzle and its preview start from `gootip-email-templates`.
- [x] The Auth entry point is discovered under `src/emails/auth/` and builds its SES artifact under `dist/auth/`. Only the Auth email appears in preview and produces an SES artifact. The shared layout renders through that entry point.
- [x] The OTP email preview uses the shared layout and synthetic data. The deployed artifact contains the expected subject, HTML, text, and literal placeholder. The subject contains no code.
- [x] Floci registers the artifact and renders the synthetic code with its leading zero preserved in both body variants.
- [x] The reviewed AWS dev deployment registers the same built artifact and validates a synthetic SES render. Publication works independently of the CMS OTP worker.
- [x] The README in `gootip-email-templates` documents local preview, the artifact contract, where Auth and future Notifications templates belong, and how each domain uses the shared layout.

## Dev verification

The approved dev publication rebuilt the SES artifact from commit
`1d8ebc8d0292c8d9b6c7a22ecccf15b3a6f6ebf6` and compared it with the transferred
release input before obtaining AWS credentials. The deployment job verified
that the stored `cms-sign-in-code` template in `us-east-2` matched that artifact.
SES rendered the synthetic code `012345` in both `text/plain` and `text/html`.

[Successful SES dev publication and render](https://github.com/matiasalbarenque/Gootip/actions/runs/53207431254/job/164769334063)

## Decisions

- Use one Maizzle package and keep source and artifact paths scoped by domain. Auth consumes the stored template by its SES name `cms-sign-in-code` and owns the OTP delivery logic.
- Use Maizzle at build time and SES v2 for the final render. CI builds and validates the artifact. The reviewed deployment owns remote publication.
- Preserve compatibility with active consumers when updating a template under the same name. Publish a new name before switching a consumer to an incompatible variable contract.

## Risks

| Risk                                                            | Mitigation                                                                                             |
| --------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------ |
| Vue or an HTML transformer resolves a placeholder at build time | Test the literal placeholder in both generated bodies and the substituted value through SES rendering. |
| Template updates break an active consumer                       | Verify the published artifact with synthetic data and preserve or version the variable contract.       |

## References

- [Maizzle build setup](https://maizzle.com/docs/installation/manual)
- [Maizzle template discovery and output](https://maizzle.com/docs/development/templates)
- [Maizzle reusable layouts](https://maizzle.com/docs/components/layout)
- [Maizzle raw placeholders](https://maizzle.com/docs/components/raw)
- [Amazon SES v2 stored templates](https://docs.aws.amazon.com/ses/latest/dg/send-personalized-email-api.html)
- [Amazon SES v2 test render](https://docs.aws.amazon.com/ses/latest/APIReference-V2/API_TestRenderEmailTemplate.html)
