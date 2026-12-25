# SPEC 01 — Vite CMS login and shell

> **Status:** Implemented
> **Depends on:** [Storefront SPEC 04](../../gootip-front/specs/04-better-auth-persistent-session.md) for the existing Better Auth OAuth provider, issuer, and role claim contract.
> **Date:** 2026-12-24
> **Objective:** Create a local Vite CMS SPA that signs in `editor` and `admin` users with OAuth PKCE and opens an empty Home shell.

## Scope

**In:**

- Create `gootip-front-cms/` at the repository root as a separate pnpm package using the repository's Node and pnpm versions, React, Vite, TypeScript, Tailwind CSS v4, and the same coss UI approach as `gootip-front`.
- Follow the component and source conventions documented by `gootip-front/AGENTS.md`, including kebab-case paths, feature components separated by responsibility, arrow functions, typed props, and English UI strings.
- Recreate the `gootip-front` login visual design and its loading and invalid-credentials states at `/login`.
- Authenticate against local Gootip Auth using email and password, then use OAuth Authorization Code with PKCE S256 as a public client. Keep OAuth access tokens in memory only; do not persist them in `localStorage` or `sessionStorage`.
- Register the CMS OAuth client through a one-time administrative script in `gootip-auth`. The public client has no client secret, requires PKCE, allows only the exact local callback `http://localhost:5173/auth/callback`, and requests the Core resource and required identity scopes.
- Add the local CMS origin to Auth's trusted-origin and CORS configuration without removing the local storefront origin. This spec does not change deployed AWS configuration.
- Permit only `editor` and `admin` roles to enter the CMS. Reject a `user` account after sign-in, clear its Auth session, and show an inline access-denied message on `/login`.
- After successful authentication, show an empty protected application shell with a left sidebar containing `Home`. The Home page has no content-management controls in this spec.
- Provide sign-out that clears in-memory tokens and ends the Auth session.
- Treat the 15-minute access token expiry as session expiry. Return the user to `/login` with a clear session-expired message; do not add refresh-token handling in this spec.
- Run the app locally at `http://localhost:5173` against the existing local Auth service and the existing `editor`, `admin`, and `user` accounts.

**Out of scope (for future specs):**

- Product, category, price, image, carousel, page, or promotion management.
- Creating, editing, or deleting Auth users from the CMS.
- AWS hosting, deployment, public domains, or dev environment activation.
- Storefront role restrictions; those belong to [Storefront SPEC 05](../../gootip-front/specs/05-storefront-user-only-access.md).
- BFF routes, server-side rendering, persistent OAuth token storage, and refresh-token rotation.
- New Core API endpoints or catalog authorization changes.

## Data model

This spec introduces no database structures. It reuses Auth users and their existing `user`, `editor`, and `admin` roles.

The browser keeps only this session state in memory:

```ts
{
  accessToken: string | null;
  role: 'editor' | 'admin' | null;
  expiresAt: number | null;
}
```

The Auth database stores one public OAuth client for the CMS, with the exact local callback, no client secret, Authorization Code grant, and PKCE S256 requirement. The provisioning script prints only the public client ID and does not print credentials or database values.

## Implementation plan

1. Create the `gootip-front-cms` package with the pinned repository toolchain, Vite, React, TypeScript, Tailwind CSS v4, and the coss component setup used by `gootip-front`. Add the Vite app entry point and `/login` route. Manual: `pnpm dev` serves the app on port `5173`.
2. Extend local Auth trusted-origin and CORS configuration to include `http://localhost:5173` while retaining existing local origins. Add a guarded `gootip-auth` command that creates exactly one public CMS OAuth client through the authenticated Auth administration API. It must stop if the callback is already registered and must not create or print a client secret. Manual: the command registers one client in local Auth and a repeat run exits without creating a duplicate.
3. Implement the login form against local Auth and the Authorization Code with PKCE S256 flow. Validate `state` and the exact callback, exchange the code as a public client, and keep the access token in memory. Manual: valid local credentials complete the callback without a client secret; invalid credentials remain on `/login` with an inline error.
4. Check the Auth-returned role and permit only `editor` and `admin`. Reject `user`, clear the Auth session, and keep the user on `/login` with an access-denied message. Add sign-out and session-expiry handling. Manual: the existing three account roles produce the expected access result and sign-out returns to `/login`.
5. Add the protected empty application shell with a left sidebar and `Home` navigation item. Manual: signed-in editor and admin accounts see the shell; direct navigation without an allowed session returns to `/login`.
6. Run `pnpm lint`, `pnpm format:check`, `pnpm exec tsc --noEmit`, and `pnpm build`. Verify the login, role denial, shell, token expiry, and sign-out in a local browser without adding test files.

## Acceptance criteria

- [x] `gootip-front-cms/` is a separate pnpm package at the repository root and runs locally on port `5173`.
- [x] The `/login` page reproduces the current storefront login design and its loading and error states.
- [x] The CMS uses OAuth Authorization Code with PKCE S256 as a public client and contains no client secret.
- [x] Auth has one registered CMS client with the exact local callback and does not lose the existing storefront trusted origin.
- [x] `editor` and `admin` accounts can enter the CMS; a `user` account is rejected and shown an access-denied message.
- [x] The authenticated shell has a left sidebar with `Home` and an empty Home page.
- [x] OAuth access tokens exist only in browser memory and are absent from local and session storage.
- [x] Sign-out clears the CMS session and returns to `/login`.
- [x] An expired 15-minute access token returns the user to `/login` with a session-expired message.
- [x] Lint, format check, TypeScript check, and production build pass without adding test files.

## Decisions

- **Yes:** Vite and a client-rendered SPA. The CMS is private and does not need search indexing or server-rendered pages.
- **Yes:** OAuth Authorization Code with PKCE S256. The CMS is a public browser client and has no client secret.
- **Yes:** Keep the OAuth access token in memory and require a new sign-in after expiry. This keeps the first implementation free of a BFF and refresh-token flow.
- **Yes:** Reuse local Auth users. CMS access depends on the existing `editor` and `admin` roles.
- **Yes:** Keep the initial shell empty except for Home. Catalog and content sections belong to later specs.
- **No:** Public registration. User creation belongs to a later admin-only CMS spec.
- **No:** AWS deployment or dev activation. This first implementation is local only.

## Risks

| Risk                                                                         | Mitigation                                                                                                  |
| ---------------------------------------------------------------------------- | ----------------------------------------------------------------------------------------------------------- |
| The CMS origin is absent from local Auth CORS or trusted origins.            | Add the CMS origin without replacing the storefront origin and verify sign-in from the local browser.       |
| A public client is mistakenly provisioned with a secret or a broad callback. | Register `token_endpoint_auth_method: none`, require PKCE S256, and allow only the exact loopback callback. |
| A browser-only role check is treated as API authorization.                   | Keep Core as the authority for protected catalog operations; the CMS role check controls its UI entry only. |

## What is **not** in this spec

- CMS content management or media uploads.
- CMS user administration.
- Storefront access policy changes.
- AWS hosting or deployment.

Each belongs in a separate spec.
