# SPEC 04 — Persistent storefront sessions with Better Auth

> **Status:** Draft
> **Depends on:** [Front SPEC 03](03-better-auth-bearer-client.md) for the existing forms and Auth integration.
> **Date:** 2026-12-14
> **Objective:** Keep Gootip users signed in across reloads using a secure storefront session and Better Auth refresh tokens while retaining the existing login and signup screens.

## Scope

**In:**

- Reuse `/login`, `/signup`, `LogInCard`, and `SignUpCard` for email and password. Keep the current form validation, loading states, and inline errors.
- Run the local storefront at `https://localhost:3001` and connect it to Gootip Auth in AWS `dev` over HTTPS. Use the API Gateway HTTPS endpoint for the Auth Lambda and register the local storefront callback explicitly. Verify the existing endpoint and routes before planning any required dev changes. [AWS Lambda proxy integration](https://docs.aws.amazon.com/apigateway/latest/developerguide/http-api-develop-integrations-lambda.html)
- Configure Better Auth as the OAuth provider for the first-party storefront. Use Authorization Code with PKCE, validate `state` and the callback, and continue authorization from the storefront's own forms. [Better Auth sign-in flow](https://better-auth.com/docs/plugins/oauth-provider/sign-in-flow)
- Have the Next.js server exchange the authorization code, manage access and refresh tokens, and issue a storefront session cookie. Restore the storefront session on reload and refresh the access token on demand through Better Auth's `refresh_token` grant. [Better Auth OAuth tokens](https://better-auth.com/docs/plugins/oauth-provider/tokens)
- Add `Sign out` to the account menu for signed-in users. Keep `Sign in` and `Sign up` for signed-out users. Revoke the refresh grant, end the current storefront session, and clear its cookie on sign-out.
- Verify OAuth JWT compatibility against the existing read-only protected Core operation `GET /api/admin/products?page=1&limit=1`.

**Out of scope (for future specs):**

- A separate hosted login or registration app, third-party OAuth clients, and social login.
- A remembered-email setting or an opt-in control for session persistence.
- Staging, production, new custom domains, or unrelated AWS changes.
- Broad Core authorization changes, catalog writes, and an admin screen in the storefront.

## Data model

| Item                                       | Owner and lifetime                                                                                                                                                                                                                                                                   |
| ------------------------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| Better Auth user, session, and OAuth grant | Gootip Auth. Use the OAuth Provider schema and the reviewed Auth migration workflow.                                                                                                                                                                                                 |
| Storefront session cookie                  | `gootip_session` on the storefront origin. Store an opaque session identifier and set `HttpOnly`, `Secure`, `SameSite=Lax`, and `Path=/`. Issue a browser-session cookie that survives reloads.                                                                                      |
| Storefront server session                  | Associate the session identifier with the user, `accessToken`, `accessTokenExpiresAt`, and `refreshToken`. Keep credentials in server-only storage that works across Next.js instances. Expire the record with the applicable session or grant policy and invalidate it on sign-out. |
| Core access JWT                            | Issue for the Core resource with a 15-minute lifetime, `sub`, and the existing catalog `role` contract. Verify issuer, audience, signature, and expiry against the contract used by Core and API Gateway.                                                                            |

The cookie and server session replace the browser JWT as the storefront's authentication source. The browser receives only the session identifier and the user data needed by the UI. The first implementation step records the storage and refresh coordination design for the deployed Next.js runtime. The session backend must support an atomic refresh-token replacement or equivalent per-session coordination across instances. A new storage service or broader IAM needs a separate review before implementation.

## Implementation plan

1. **Verify the dev contract.** Inspect the Auth API Gateway routes, current issuer and audience, Better Auth versions, and the protected Core route. Define the exact local and dev callback allowlists and use a fixed first-party client. Record the server-side session storage, how concurrent refreshes coordinate across Next.js instances, and how the OAuth issuer, audience, and role reach Core. Use existing dev services where they satisfy this contract.
2. **Enable Better Auth's OAuth provider locally.** Update `gootip-auth/src/auth/auth.ts` and the Auth configuration and route contracts for the provider, its reviewed additive schema migration, metadata, and client registration. Confirm the OAuth authorization code and refresh grants work against the local Auth database before changing dev. Configure trusted origins and explicit callback URIs with PKCE. [Better Auth OAuth Provider](https://better-auth.com/docs/plugins/oauth-provider)
3. **Route the existing forms through the server.** Add the Next.js auth Route Handlers under `gootip-front/src/app/api/auth/` and keep provider calls in a server-only module. Wire `src/modules/app/login.tsx` and `src/modules/app/signup.tsx` to continue the signed authorization request from the existing screens and exchange the callback code on the server. Set the storefront cookie after a successful exchange.
4. **Restore sessions and refresh JWTs.** Replace the in-memory-token navigation in `src/modules/app/auth-session.tsx` with server-session checks. Route the protected Core probe through Next.js. When the JWT expires, call Better Auth and atomically save the rotated refresh token. When the session or grant is invalid, return to `/login` and show `Session expired`.
5. **Wire account navigation and sign-out.** Update `src/components/layouts/top-bar.tsx` to show the appropriate account actions. Implement sign-out with a protected server-side POST that invalidates the storefront session, revokes the OAuth refresh grant, and clears the cookie. Review CSRF protection on cookie-authenticated mutations.
6. **Activate and verify in AWS dev.** Use the reviewed dev release procedure for any Auth configuration, migration, or API Gateway route changes identified in step 1. Review the legacy token endpoints and their retirement before the cutover. Verify the real provider from the local storefront and run the protected Core operation with the new OAuth JWT. [Dev release procedure](../../gootip-infra/README.md#manual-dev-release-candidate-publication-spec-11)

## Acceptance criteria

- [ ] The local storefront signs in and registers test users through the existing screens against Gootip Auth in AWS `dev` over HTTPS.
- [ ] Login and signup redirect to `/`. Invalid credentials show an inline error and do not create a storefront session.
- [ ] A successful callback issues `gootip_session` with `HttpOnly`, `Secure`, `SameSite=Lax`, and `Path=/`. Refresh and access tokens are absent from browser Web Storage and browser-facing response bodies.
- [ ] Reloading `/` keeps the user signed in while the storefront session is valid. An invalid or missing session redirects to `/login`.
- [ ] With a short-lived JWT in an isolated test, an authenticated call after expiry succeeds through Better Auth's `refresh_token` grant. The next refresh uses the replacement refresh token. Two concurrent requests at expiry complete without causing a replay failure or requiring another login.
- [ ] `Sign out` revokes the refresh grant and clears the cookie. Reloading the storefront requires login, and the revoked grant cannot refresh.
- [ ] An unregistered callback URI and a mismatched callback `state` are rejected. Cross-site requests cannot execute the cookie-authenticated sign-out mutation.
- [ ] `GET /api/admin/products?page=1&limit=1` returns `200` in dev with an OAuth JWT for an `editor` or `admin` fixture. A valid `user` JWT returns `403`. An expired JWT or one for the wrong audience is rejected. The probe creates or modifies no catalog data.
- [ ] Frontend lint, format check, TypeScript, and build pass. Focused Auth and Core checks pass for changed code or contracts. Record the browser and API results without logging credentials or raw tokens.

## Decisions

- AWS `dev` is the highest target environment for this portfolio project. The local storefront and deployed dev checks use the dev provider over HTTPS.
- The storefront owns the login and signup screens. Better Auth owns the identity, OAuth grant, and token issuance.
- Use the OAuth Provider's rotating refresh tokens. The server performs the refresh and keeps both tokens away from browser JavaScript.
- Reuse one existing, read-only Core endpoint for the compatibility gate. This verifies the real authorization contract without adding catalog functionality.

## Risks

| Risk                                                                             | Mitigation                                                                                                                                                                                                            |
| -------------------------------------------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| The local app and dev storefront use different callback URLs.                    | Register exact callbacks and verify the signed authorization request and callback `state`. Keep storefront cookies scoped to their own origins.                                                                       |
| Concurrent requests race during refresh-token rotation.                          | Coordinate refresh by session and write the replacement token atomically before serving later refresh calls.                                                                                                          |
| Existing Core authorizers accept a different issuer, audience, or role shape.    | Verify the contract before the dev rollout. Test allowed and denied requests through the real protected route.                                                                                                        |
| Existing session JWTs could be confused with OAuth access tokens during cutover. | Review the legacy `/api/auth/token` and `set-auth-jwt` paths and the resource-server checks together before activation. [Better Auth JWT provider mode](https://better-auth.com/docs/plugins/jwt#oauth-provider-mode) |
| Cookie-authenticated actions receive requests from another site.                 | Validate the request origin and apply CSRF protection to state-changing storefront handlers.                                                                                                                          |
