# SPEC 04 — Better Auth session recovery and silent renewal

> **Status:** Implemented
> **Depends on:** [CMS SPEC 01](01-vite-cms-login-and-shell.md) and [CMS SPEC 02](02-better-auth-cms-client.md).
> **Date:** 2026-12-29
> **Objective:** Keep the static CMS signed in across page reloads and access-token expiry by silently renewing Core access through the existing Better Auth session cookie.

The current CMS restores a session by navigating through Auth on reload. Its optional refresh-token flow renews access in an open tab and loses the refresh token when the document reloads. This spec makes the Better Auth session the source of continuity and performs authorization in the background. The installed Better Auth 1.7.20 provider was verified in isolation to return the authorization callback as JSON when an authenticated request uses `prompt=none` with `Accept: application/json`. The same request without a session cookie returned `login_required`. [Better Auth session management](https://better-auth.com/docs/concepts/session-management) · [OpenID Connect authentication request](https://openid.net/specs/openid-connect-core-1_0.html#AuthRequest)

## Scope

**In**

- Restore access on protected CMS routes using the existing `HttpOnly` Better Auth session cookie and keep the current path, query, and fragment.
- Renew the Core access token in the background at expiry and obtain a valid token before sending a protected request. Share one pending authorization per tab across startup, the expiry check, and concurrent protected requests.
- Keep the current sign-in and sign-out UI, exact CMS OAuth callback, public client, PKCE S256, Core resource and issuer, and `editor` and `admin` access rules.
- Verify the local CMS and Auth at `http://cms.gootip.localhost:5173` and `http://auth.gootip.localhost:3000`. Document the cookie and origin requirements for a future hosted environment. [Better Auth cookies and cross-domain setups](https://better-auth.com/docs/concepts/cookies#safari-itp-and-cross-domain-setups)

**Out of scope**

- A CMS backend, new Auth endpoints, database migrations, and changes to storefront or Core authorization.
- Persistent OAuth tokens in browser storage, OAuth refresh-token issuance in the CMS flow, and changes to existing live OAuth grants.
- AWS deployment, new domains, and deployment routing changes.

## Data model

| State                                                             | Owner                                        | Lifetime                                                              |
| ----------------------------------------------------------------- | -------------------------------------------- | --------------------------------------------------------------------- |
| Better Auth session and `HttpOnly` session cookie                 | Existing Auth service and browser cookie jar | Configured Better Auth session policy                                 |
| `CmsSession` with `accessToken`, `expiresAt`, and `role`          | CMS document memory                          | Until token expiry, session replacement, sign-out, or document reload |
| Silent authorization `state` and PKCE verifier                    | CMS document memory                          | One authorization attempt                                             |
| `gootip-cms-oauth-flow` with `state`, `verifier`, and `expiresAt` | CMS `sessionStorage`                         | Existing interactive sign-in callback, consumed once                  |

The flow introduces no database structures. Remove the CMS session-expiry storage marker and use the Auth cookie for recovery eligibility. Discard a legacy marker if present. Keep access tokens out of persistent browser storage and URLs. [RFC 10017 on browser token storage](https://www.rfc-editor.org/rfc/rfc10017.html#section-8.5)

## Implementation plan

1. In `src/lib/cms-oauth.ts`, share the current PKCE generation, callback validation, code exchange, and token claim checks between interactive sign-in and silent authorization. The silent request is a credentialed `GET /api/auth/oauth2/authorize` with `prompt=none`, `Accept: application/json`, the configured client and Core resource, and scope `openid profile`. Treat the returned callback URL as data. Validate its exact origin and path, issuer, state, and single code before exchanging the code through `/api/auth/oauth2/token`. Use the existing credential-free token exchange.
2. In `src/main.tsx`, `src/app.tsx`, and `src/routes.tsx`, keep the protected route pending until startup restoration resolves. A valid response opens the existing URL directly. A valid `login_required`, `interaction_required`, `consent_required`, or `account_selection_required` response opens `/login` once. A transient network or server failure shows a retry action at the current URL. A malformed or mismatched response fails closed with protected content hidden. Explicit visits to `/login` use the interactive form.
3. In `src/lib/cms-oauth.ts`, `src/lib/cms-session.ts`, and `src/services/api-client.ts`, route token expiry and protected Core calls through one pending silent authorization. Use a still-valid token when available. Wait for authorization before sending a request that requires a token. Keep the current page and form state during renewal. On a transient failure, keep the page available for retry and withhold protected requests until a valid token is available. Surface an already-sent mutation's result without replaying it automatically.
4. In `src/lib/auth-session.ts` and `src/app.tsx`, clear the in-memory session on sign-out and prevent a pending authorization from restoring it. Keep the credentialed Better Auth sign-out call. Handle a lost Auth session or an ineligible role during renewal through the existing login and role-denied flows. Remove the superseded CMS refresh-token path and `VITE_CMS_OAUTH_REFRESH_ENABLED` from the CMS and update the CMS setup instructions in `../gootip-auth/README.md` to describe cookie-based renewal.
5. Cover the network contract and session transitions in `test/cms-oauth.spec.ts`, `test/auth-session.spec.ts`, and `test/categories.spec.ts`. Document the local browser verification workflow and the supported same-site cookie setup. For future hosting, use a same-site Auth origin or a same-origin hosting rewrite to the existing Auth service if browser cookie restrictions require one. Preserve the configured issuer and exact callback in either setup.

## Acceptance criteria

- [x] Reloading or opening a protected deep link with a live Auth cookie restores the CMS for an `editor` or `admin`, including the original path, query, and fragment. The browser stays on the CMS origin throughout restoration.
- [x] A short-lived Core token expires while a category form is open. The CMS renews it without navigating or losing form input, and the next authorized save uses the new token exactly once.
- [x] Concurrent protected requests and an expiry check share one silent authorization and one code exchange within a tab. React development effect replay does not duplicate the exchange.
- [x] Each successful CMS authorization requests `openid profile`. OAuth access or refresh tokens never appear in `localStorage`, `sessionStorage`, browser URLs, or logs.
- [x] An absent or expired Auth session returns the user to `/login` once. An account with role `user` cannot open the protected shell or send an authenticated CMS write.
- [x] A mismatched state, issuer, or callback URL prevents the token exchange. A token with an unexpected issuer or audience, invalid expiry, or unsupported role never reaches a Core request.
- [x] A transient Auth failure leaves the original route available for retry and prevents writes with stale credentials. Retrying restoration after Auth recovers succeeds without asking for credentials again while the Auth cookie remains valid.
- [x] Signing out while silent authorization is pending clears the session even if that authorization completes afterward. Reloading a protected URL after successful Auth sign-out opens `/login`.
- [x] Existing email sign-in, invalid credential feedback, role checks, and Categories navigation still work against local Auth. CMS format, lint, type checks, tests, and build pass.

Chromium verified the workflow against local Auth and Core using the `editor`
and `user` fixtures. The check shortened the client-side expiry for one token
response to verify renewal in an open form. It intercepted the category save
after checking the new authorization header, leaving local catalog data intact.
Automated tests also cover `admin` renewal, callback and claim rejection,
concurrent writes, and sign-out during a pending exchange. [Local verification workflow](../../gootip-auth/README.md#verify-silent-cms-authorization)

## Decisions

- Keep the CMS as a public OAuth client. The existing Auth cookie proves that the user has a session. Core continues to receive resource-scoped OAuth access tokens from the current issuer.
- Use background authorization both at startup and during an active visit. The same flow serves reloads and expiry, with no dependency on an earlier tab-local marker.
- Keep the JWT plugin's legacy `/api/auth/token` endpoint disabled in OAuth mode. The CMS obtains Core tokens through the existing OAuth provider.

## Risks

| Risk                                                              | Mitigation                                                                                                              |
| ----------------------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------- |
| Browser cookie policy blocks requests to a cross-site Auth origin | Verify the local same-site setup and document the same-site or hosting rewrite requirement for future deployments.      |
| A stale authorization response arrives after sign-out             | Invalidate the pending attempt and reject its result before updating the in-memory session.                             |
| A user's role changes while the CMS is open                       | Check the role on each newly issued token before protected requests resume. Core remains responsible for authorization. |
