---
name: project-conventions
description: Apply gootip-email-templates conventions when creating or reviewing Maizzle templates, Vue components, TypeScript files, or package specs.
---

# Gootip Email Templates Project Conventions

Use these conventions within `gootip-email-templates`. Read the [Maizzle skill](../maizzle/SKILL.md) for framework behavior and email client compatibility. Use `src/emails/auth/cms-sign-in-code.vue` and `src/components/layout/gootip-email-layout.vue` as references for template composition.

## File placement and naming

- Put standalone templates under `src/emails/<domain>/`. Use `src/emails/auth/` for authentication and `src/emails/notifications/` when Notifications templates are introduced. Discover only template entry points in Maizzle's `content` configuration.
- Put layouts and components shared across domains under `src/components/`. Put reusable components specific to one domain under `src/modules/<domain>/`. Keep shared components free of domain dependencies. Compose the shared layout through its default slot and keep message copy and SES variables in the template that owns them.
- Use kebab-case for filenames and directories. Use PascalCase for Vue component names in templates and imports. Follow the template's spec for published SES names and artifact paths.

## Vue and TypeScript

- Use `<script setup lang="ts">` for Vue scripts and arrow functions for custom TypeScript helpers. Use `defineProps<T>()` for component props.
- Define named types in `src/typings/` when a template or component has its own props or data contract. Mirror the path relative to `src/` and import types with `import type`. For example, `src/typings/emails/auth/cms-sign-in-code.ts` holds types for `src/emails/auth/cms-sign-in-code.vue`. Use the same pattern for `src/components/` and `src/modules/`.
- Keep SES template data and Vue presentation props distinct. Represent OTP values as strings so leading zeros survive. Use precise types and narrow `unknown` at the boundary where external data is read.
- Use Maizzle's `definePreviewProps()` with synthetic values for local previews. Use `Raw` to preserve SES placeholders in build output. Generate Maizzle's editor declarations with `pnpm postinstall` when needed and keep `.maizzle/` out of Git.

## Styling and language

- Compose Maizzle's email primitives and use Tailwind utilities for styling. Follow the Maizzle skill for layout and email client behavior.
- Write specs, documentation, comments, and email copy in English. Use the package's `.oxfmtrc.json` for formatting.

## Review checklist

- [ ] Paths match the owning domain and shared components have no domain dependencies.
- [ ] Names, Vue props, type locations, and English copy follow these conventions.
- [ ] Run `pnpm format:check` when changing source or package configuration. For template changes, run `pnpm build` and check the generated HTML and text for the expected copy and SES placeholders. Check the local preview when changing preview data or layout.
