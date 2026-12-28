# SPEC 03 — CMS categories list

> **Status:** Implemented
> **Depends on:** [CMS SPEC 01](01-vite-cms-login-and-shell.md) for the protected CMS shell.
> **Date:** 2026-12-27
> **Objective:** Add a Categories section to the CMS that displays mock categories in a coss UI table with placeholder creation, editing, and deletion controls.

The mock rollout below was completed before the
[Core API integration](../../gootip-core/specs/08-category-api-for-cms.md).
The CMS now lists, views, creates, and edits categories through
`src/services/categories.ts`. Set `VITE_CORE_URL=http://127.0.0.1:3005` in
`.env.local` to use the Core port published by Docker. The browser calls the
configured origin directly in all modes. The local Core HTTP server allows
`http://cms.gootip.localhost:5173` through CORS.

## Scope

**In**

- Add `Categories` to the CMS sidebar and open `/categories` inside the existing protected shell for `editor` and `admin` users.
- Show the `Categories` title and the `New` button above the table.
- Render one row per mock category using the coss UI `Table` primitive. Show the category name in `Name` and grouped pencil and cross buttons in `Actions`.
- Render `New`, `Edit`, and `Delete` as enabled placeholders. Give each icon button an accessible name that identifies its category, such as `Edit Beverages` or `Delete Beverages`.

**Out of scope**

- Category creation, name editing, and deletion, including forms, dialogs, and action destinations.
- Core API integration, persistence, and database changes.

## Data model

Each mock category has a stable string `id` and a display `name`. Store the fixture in `src/pages/categories-page.tsx` and use `id` as the row key.

| `id`        | `name`    |
| ----------- | --------- |
| `beverages` | Beverages |
| `snacks`    | Snacks    |
| `pantry`    | Pantry    |

## Implementation plan

1. Add the existing coss UI table primitive from `gootip-front/src/components/ui/table.tsx` to the CMS at `src/components/ui/table.tsx`.
2. Create `src/pages/categories-page.tsx` with the mock fixture and a semantic coss UI table. Add `New` above the table and use `lucide-react` for the grouped pencil and cross buttons in each row.
3. Use React Router for CMS navigation. In `src/routes.tsx`, register Home and Categories as child routes of the protected `*` route. Keep Home as the index at `/` and mount Categories at `/categories`. In `src/modules/app/cms-shell.tsx`, use `NavLink` for the sidebar items and render `Outlet` in `MainLayout`.

## Acceptance criteria

- [x] Signed-in `editor` and `admin` users can open `/categories` from the sidebar, return to Home, and use browser Back and Forward between the two pages. The current item is indicated in the sidebar.
- [x] Opening `/categories` without a CMS session redirects to `/login`.
- [x] The `New` button appears above the coss UI table, which shows `Beverages`, `Snacks`, and `Pantry` in fixture order with one pencil and one cross button per row.
- [x] `New` and the row actions are enabled. Activating them leaves the page and data unchanged. Each row action has an accessible name that identifies its category.
- [x] The table displays its rows without making any category API requests.
- [x] `pnpm format:check`, `pnpm lint`, `pnpm exec tsc --noEmit`, `pnpm test`, and `pnpm build` pass in `gootip-front-cms`.

## Decisions

- Use the authenticated shell as the parent route for Home and Categories. React Router manages the browser history and active sidebar links.
- Keep the mock data next to the page that renders it. The fixture covers the fields needed for the list.
- Use enabled placeholder controls for the future category creation, editing, and deletion workflows.
