# Gootip CMS

Before editing CMS code or specs, read the
[project conventions](.agents/skills/project-conventions/SKILL.md).
Use a comparable CMS file as a reference for file placement, imports, and
component structure.

Before handoff, apply the guide's verification checklist to the changed files,
including new files. Check naming, prop type placement, prop destructuring,
and UI copy directly in the changes, alongside the package's format, lint,
and type checks.

Put shared Core API reads and writes in `src/services/`, with one file per
resource. Name operations by intent, such as `listCategories` and
`updateCategory`. Use the shared `fetch` client for HTTP and session handling.
Keep form events, loading feedback, and navigation in the calling UI.
