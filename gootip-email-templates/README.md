# Gootip Email Templates

Shared Maizzle templates for transactional email sent through Amazon SES.
The [implementation spec](specs/01-transactional-email-templates.md) covers
the build, preview, and publication workflow.

## Maizzle development

Read and apply the [Maizzle skill](.agents/skills/maizzle/SKILL.md) whenever
you build, edit, preview, or debug Maizzle templates or their configuration.
The skill includes references for components, styling, and email client
compatibility.

From this package directory, run `pnpm install --frozen-lockfile` and
`pnpm dev` to preview the Auth template with synthetic data. Run `pnpm build`
to produce `dist/auth/cms-sign-in-code.json`. Its `TemplateContent` contains
the subject, HTML, and plain text. Both bodies contain the literal `{{otp}}`
placeholder, which SES replaces with a six-digit string.

Auth templates live under `src/emails/auth/`. Future Notifications templates
belong under `src/emails/notifications/`. Both domains can compose the shared
layout from `src/components/layout/`.

## Verify the build in Floci

Start [local Floci](../gootip-infra/README.md#local-floci-spec-18), then run
the following from this package directory with AWS CLI v2 and Python 3.

```bash
pnpm build
python3 scripts/verify-ses-template.py
```

The script registers the JSON artifact in the local emulator, compares it with
the stored template, and checks that both MIME parts contain the synthetic code
`012345`. If a template with the same name already exists, the script checks its
content before rendering.

## Publish to SES dev

The `Publish dev release candidate` workflow builds the template from `main`
and includes it in `verified-dev-release-inputs`. The `publish-ses-template`
job uses the `dev` environment and compares the downloaded JSON with a fresh
build of the same commit before obtaining AWS credentials.

Apply the reviewed bootstrap IAM change before the first publication. The dev
deployment role can create, read, update, and test-render only the
`cms-sign-in-code` template in `us-east-2`. After publication, the job compares
the stored content and checks both MIME parts using synthetic template data.

To update the template, review a change to its source on `main` and dispatch the
same workflow. Keep `otp` compatible with existing consumers. For a change to
the variable contract, publish a new template name before switching consumers.
