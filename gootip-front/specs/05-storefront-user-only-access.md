# SPEC 05 — Restrict storefront access to user accounts

> **Status:** Implemented
> **Depends on:** [SPEC 04](04-better-auth-persistent-session.md) for the existing OAuth callback, encrypted session cookie, and Auth role claim.
> **Date:** 2026-12-24
> **Objective:** Allow only Auth accounts with the `user` role to enter the Gootip storefront and reject `editor` and `admin` accounts.

## Scope

**In:**

- Enforce the role policy in the Next.js server-side OAuth callback before issuing the storefront session cookie.
- Validate the Auth-signed access token's signature, issuer, audience, and expiry before trusting its `role` claim.
- Allow only `role: user` to establish a storefront session. Reject `editor`, `admin`, missing, malformed, or unrecognized roles.
- On rejection, do not issue the storefront session cookie, revoke the OAuth grant when available, and redirect to `/login` with a clear access-denied message.
- Apply the same role policy when checking or refreshing an existing storefront session so an editor or admin session cannot continue through a previously issued cookie.
- Keep the existing login and public signup screens. Auth's default role remains `user`, so newly registered storefront users retain storefront access.
- Keep Core authorization unchanged. Core continues to require `editor` or `admin` for catalog administration endpoints.

**Out of scope (for future specs):**

- Changes to CMS login or CMS role access.
- Changes to Auth user roles, role assignment, or CMS user administration.
- New catalog permissions or Core API endpoints.
- Storefront redesign, account features, or AWS deployment changes unrelated to this policy.

## Data model

This spec introduces no new data structures. It uses the signed `role` claim already issued by Gootip Auth and the existing encrypted storefront session cookie.

## Implementation plan

1. Add a server-side role-validation helper in `gootip-front` that verifies the Auth-signed access token against the configured issuer, audience, and JWKS, then accepts only the `user` role. Manual: valid signed user tokens pass; editor, admin, expired, malformed, and wrong-audience tokens fail.
2. Update the OAuth callback to validate the role before setting `gootip_session`. On denial, revoke the grant when possible, clear any flow cookie, and redirect to `/login?reason=access-denied`. Manual: an editor or admin callback leaves no storefront session cookie.
3. Apply the same validation to session checks and refresh results. Clear a session cookie that contains a token with a disallowed role, and ensure protected storefront routes return the user to `/login`. Manual: an existing disallowed session cannot access `/` or the account menu.
4. Add an English access-denied message to the login page while preserving the current invalid-credentials and session-expired messages. Manual: denial is distinct from an invalid password and a normal expired session.
5. Run `pnpm lint`, `pnpm format:check`, `pnpm tsc --noEmit`, and `pnpm build`. Verify local login with the existing `user`, `editor`, and `admin` accounts without adding test files.

## Acceptance criteria

- [x] A signed-in `user` account can establish a storefront session and access protected storefront routes.
- [x] `editor` and `admin` accounts cannot establish or retain a storefront session.
- [x] A rejected callback does not set `gootip_session` and clears the sign-in flow cookie.
- [x] Existing cookies for a disallowed role are cleared on the next session check or refresh.
- [x] The login page shows a clear access-denied message for editor and admin accounts.
- [x] Invalid, expired, malformed, wrong-issuer, and wrong-audience tokens fail closed.
- [x] Public signup remains available and newly registered users retain the default `user` role.
- [x] Core continues to accept editor and admin catalog authorization and reject ordinary user catalog access.
- [x] Lint, format check, TypeScript check, and production build pass without adding test files.

## Decisions

- **Yes:** The storefront admits only `user` accounts. It is the customer-facing application.
- **Yes:** Editors and admins use the CMS for administrative work and are denied storefront sessions.
- **Yes:** Enforce the role in Next.js server code using a verified Auth token. Client-side route hiding alone is insufficient.
- **Yes:** Preserve public signup for customer accounts; Auth already assigns new users the `user` role.
- **No:** Change Core's editor/admin policy. The CMS will use those existing protected catalog operations.

## Risks

| Risk                                                          | Mitigation                                                                                       |
| ------------------------------------------------------------- | ------------------------------------------------------------------------------------------------ |
| The role claim is decoded without signature verification.     | Verify the JWT against Auth JWKS and check issuer, audience, and expiry before reading the role. |
| Existing editor/admin cookies remain usable after the change. | Apply the role check to callback, session check, and refresh paths; clear rejected cookies.      |

## What is **not** in this spec

- CMS authentication or UI.
- User creation or role management.
- Core API authorization changes.
- AWS deployment.

Each belongs in a separate spec.
