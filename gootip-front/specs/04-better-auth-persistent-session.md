# SPEC 04 — Persistent storefront sessions with Better Auth

> **Status:** Approved
> **Depends on:** [Front SPEC 03](03-better-auth-bearer-client.md) for the existing forms and Auth integration.
> **Date:** 2026-12-14
> **Objective:** Keep Gootip users signed in across reloads using an encrypted browser-session cookie and Better Auth refresh tokens while retaining the existing login and signup screens.

## Scope

**In:**

- Reuse `/login`, `/signup`, `LogInCard`, and `SignUpCard` for email and password. Keep the current form validation, loading states, and inline errors.
- Run the local storefront at `https://local.gootip:3001` and connect it to Gootip Auth in AWS `dev` over HTTPS. Use the API Gateway HTTPS endpoint for the Auth Lambda and register the local storefront callback explicitly. Verify the existing endpoint and routes before planning any required dev changes. [AWS Lambda proxy integration](https://docs.aws.amazon.com/apigateway/latest/developerguide/http-api-develop-integrations-lambda.html)
- Configure Better Auth as the OAuth provider for the first-party storefront. Use Authorization Code with PKCE, validate `state` and the callback, and continue authorization from the storefront's own forms. [Better Auth sign-in flow](https://better-auth.com/docs/plugins/oauth-provider/sign-in-flow)
- Have the Next.js server exchange the authorization code and seal the access and refresh tokens in a storefront cookie. Read the cookie on reload and refresh the access token on demand through Better Auth's `refresh_token` grant. [Better Auth OAuth tokens](https://better-auth.com/docs/plugins/oauth-provider/tokens)
- Add `Sign out` to the account menu for signed-in users. Keep `Sign in` and `Sign up` for signed-out users. Revoke the refresh grant, end the current storefront session, and clear its cookie on sign-out.
- Verify OAuth JWT compatibility against the existing read-only protected Core operation `GET /api/admin/products?page=1&limit=1`.

**Out of scope (for future specs):**

- A separate hosted login or registration app, third-party OAuth clients, and social login.
- A remembered-email setting or an opt-in control for session persistence.
- Staging, production, new custom domains, or unrelated AWS changes.
- Broad Core authorization changes, catalog writes, and an admin screen in the storefront.
- Storefront session records in AWS, shared session storage, and a custom Auth session-storage API.

## Data model

| Item                                       | Owner and lifetime                                                                                                                                                                                                                                                                                                                               |
| ------------------------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| Better Auth user, session, and OAuth grant | Gootip Auth. Use the OAuth Provider schema and the reviewed Auth migration workflow for provider state.                                                                                                                                                                                                                                          |
| Storefront session cookie                  | Next.js issues a host-only `gootip_session` cookie with `HttpOnly`, `Secure`, `SameSite=Lax`, and `Path=/`. It survives reloads as a browser-session cookie. Its authenticated-encrypted payload contains `accessToken`, `accessTokenExpiresAt`, `refreshToken`, and a server-enforced expiry bounded by the applicable session or grant policy. |
| Core access JWT                            | Issue for the Core resource with a 15-minute lifetime, `sub`, and the existing catalog `role` contract. Verify issuer, audience, signature, and expiry against the contract used by Core and API Gateway.                                                                                                                                        |

Next.js derives storefront authentication from the cookie on each request. Instances of the same deployment use the same server-only cookie encryption key. Local and deployed dev storefronts use separate keys and cookies. Browser JavaScript receives only the user data needed by the UI. Better Auth manages OAuth grants and revocation in its existing provider backend.

## Step 1 contract findings

Verified on 2026-12-15 against the live dev HTTP API and its API Gateway configuration:

| Contract                         | Verified value                                                                                                                                                  |
| -------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Auth API origin and OAuth issuer | `https://nzdgsp46z3.execute-api.us-east-2.amazonaws.com`                                                                                                        |
| Existing Core JWT audience       | `gootip-auth-dev`; the OAuth resource selected for the coordinated cutover is `urn:gootip:core:dev`                                                             |
| Auth route coverage              | `ANY /api/auth`, `ANY /api/auth/{proxy+}`, and unauthenticated `GET /.well-known/openid-configuration` route to Auth                                            |
| Protected Core probe             | `GET /api/admin/products` uses the HTTP API JWT authorizer; unauthenticated request returned `401`                                                              |
| JWT identity contract            | API Gateway validates issuer, audience, signature, and expiry. Core reads `sub` and `role`; catalog access requires `editor` or `admin`, while `user` is denied |
| Auth signing contract            | Better Auth's JWT plugin uses the API origin as issuer, `gootip-auth-dev` as audience, RS256, a 15-minute expiry, and the user's `role` claim                   |

Register one fixed confidential first-party OAuth client in the dev Auth provider. Its exact redirect URI is `https://local.gootip:3001/api/auth/callback`; the Next.js server holds its client secret, and PKCE S256 remains required. The dev provider is the remote authorization server for this local storefront, so there is no separate hosted-dev storefront callback in this spec. The storefront origin/trusted-origin and CORS value for this flow is `https://local.gootip:3001`; live dev still uses `http://localhost:3000`. This branch proposes the new origin and it must be activated only through the reviewed dev release procedure.

The cookie is a versioned AES-256-GCM envelope containing the access token, access-token expiry, refresh token, and server-enforced expiry. Configure a distinct 32-byte random `STOREFRONT_SESSION_KEY` per runtime environment; supply it through the local ignored `.env.local` and the deployed runtime's secret configuration, never through a `NEXT_PUBLIC_` variable or source control. All instances of one deployment must receive the same key. A key change intentionally invalidates existing cookies; local and dev keys must never be shared.

Auth and storefront pin Better Auth 1.7.20 and 1.7.30 respectively. The matching `@better-auth/oauth-provider@1.7.20` supports `refreshTokenReuseInterval` (default `0`) by storing the rotation replay response with the refresh-token row in Auth's existing database. Once that response is stored, a repeated request with the same client, scopes, and resource gets the same replacement token response, including across Next.js instances. This requires retrying the old refresh token within the reuse interval. Before the replay response is stored, a concurrent request can still receive `invalid_grant`. Keep the interval at its default `0` to preserve strict single-use rotation. Browser-initiated protected requests must acquire the same-origin Web Locks API exclusive lock before checking or refreshing the session and hold it until the response completes. A waiting tab starts its check after the earlier response sets the replacement cookie. The next request may reach any Next.js instance because the browser sends the updated cookie and all instances share the environment key. Refreshes are limited to requests coordinated by this lock. Verify cross-tab serialization, cookie replacement, and instance independence after storefront integration and before dev activation.

## Step 2 local provider findings

- Migration `000004-auth-oauth-provider.sql` applied through the reviewed Auth runner to disposable PostgreSQL after migrations `000001` through `000003`. The runtime proof registered a confidential client with PKCE and exact callback matching, verified discovery and an RS256 access JWT with `sub` and `role`, and confirmed refresh-token rotation and `invalid_grant` on replay. After the 1.7.20 upgrade, the provider schema required no additional SQL changes and the runtime and migration suites passed again.
- The installed provider returns `invalid_redirect_uri` when registering `https://localhost:3001/api/auth/callback` for a confidential web client. Better Auth 1.7.20 adds an opt-in policy for HTTP callbacks. The local storefront uses `https://local.gootip:3001/api/auth/callback` as its exact redirect URI.
- The provider requires an absolute URI for `resource` and uses it as the access JWT audience. The isolated proof used `urn:gootip:core:local`. For dev, use `urn:gootip:core:dev` as the OAuth resource and JWT audience, and update API Gateway's expected audience to the same value in the reviewed release. This intentionally rejects legacy tokens carrying the old `gootip-auth-dev` audience after cutover.

## Step 3 local storefront findings

- The existing forms complete signup and login against local Auth at `https://local.gootip:3001`. Both flows land on `/`, and reloading `/` succeeds with the encrypted browser-session cookie. The storefront enforces a seven-day upper bound on that cookie.
- The local HTTPS checks rejected a mismatched callback `state`, a cross-origin credentials request, and a tampered session cookie. Invalid credentials returned an inline error payload without setting a cookie.

## Step 4 local session findings

- Two browser tabs checked an expired JWT against separate Next.js instances. Better Auth received one refresh request. Both tabs remained signed in using the updated cookie.
- An isolated provider issued eight-second access JWTs. Two successive renewals succeeded using the replacement refresh token, and replaying the original token returned `invalid_grant`. A cross-origin session refresh request returned `403`.
- The read-only Core probe returned `200` for an editor, `403` for a user, and `401` for an expired access token. The local test used compiled Core and a fixture that verified the JWT signature, issuer, audience, and expiry before passing claims through Core's existing API Gateway contract.

## Step 5 sign-out implementation notes

- The account menu now reflects the server-verified storefront cookie. Sign-out uses a same-origin POST under the same browser Web Lock as session refresh, revokes the OAuth refresh token using the confidential client's HTTP Basic authentication, and clears the browser cookie.
- The handler validates the exact configured `Origin`; a cross-origin request is rejected without clearing the cookie. If Auth does not confirm revocation, the local cookie is still cleared and the login page reports the remote revocation failure.
- Better Auth 1.7.20's `POST /api/auth/oauth2/revoke` accepts confidential-client authentication and `token_type_hint=refresh_token`. A local HTTPS check confirmed that the sign-out handler rejects a different `Origin` with `403` and clears `gootip_session` on a same-origin request with no valid session. In the dev browser flow, sign-out returned `204`, and Core rejected the next probe with `401`; replaying the revoked refresh token was not attempted.

## Step 6 deployment preparation

- The dev release was activated on 2026-12-15 from commit `c6a5a17c998a5a1fb7bfb8d733d616a7247030df` (GitHub Actions run `49643773824`). Terraform set `AUTH_OAUTH_RESOURCE`, `JWT_AUDIENCE`, and API Gateway's JWT audience to `urn:gootip:core:dev`, and set Auth's trusted origin/API CORS origin to `https://local.gootip:3001`. The reviewed prepare plan contained seven in-place updates and no creates, deletes, or replacements; the activation plan updated only `aws_lambda_alias.gootip_auth_stable[0]`.
- Auth migration `000004-auth-oauth-provider.sql` applied and validated successfully. Core had no pending schema migrations. Auth is active at stable version 2; Core remains at stable version 1. Auth's OAuth discovery endpoint returned `200` with Authorization Code and Refresh Token grants and PKCE S256. The protected Core route returned `401` without a token.
- The first-party confidential storefront OAuth client was registered in Auth dev on 2026-12-16 by `pnpm oauth:register-storefront`, which calls `registerStorefrontOAuthClient` in a trusted Auth process with an authenticated administrator and a verified private RDS connection. The exact callback is `https://local.gootip:3001/api/auth/callback`, PKCE is required, and the provider's default resource is `urn:gootip:core:dev`. The client ID and secret were saved only to the ignored `gootip-front/.env.local`; the file has mode `0600`, and neither credential was logged.
- The existing storefront client was authorized for the additional `profile` scope through Better Auth's authenticated admin API; its ID, secret, callback, and resource were preserved. The HTTPS callback exchanged the code, called Auth's UserInfo endpoint server-side, and stored the returned `name` in the encrypted storefront cookie. A disposable account named `SPEC04 Profile Name` completed signup, and the account dropdown displayed that exact name. The browser signed out successfully and returned to `/login`. The disposable `example.invalid` account remains in Auth dev; its generated password was not recorded.
- The HTTPS storefront signed in against dev Auth and redirected to `/`. `GET /api/auth/core-probe` returned `200` (`{"ok":true}`), confirming that Core accepted the JWT from the encrypted storefront cookie. Default-role users created through the signup form also redirected to `/`; their Core probes returned `403`, as expected for role `user`. Two disposable accounts (`SPEC04 OAuth Test` and `SPEC04 Final Acceptance Test`) with reserved `example.invalid` addresses remain in Auth dev; their generated passwords were not recorded.
- Sign-out returned `204`; the next Core probe returned `401` (`{"ok":false}`), and navigating to `/` redirected to `/login`. An invalid password showed the inline sign-in error, returned `400`, left no accepted cookie (`/api/auth/core-probe` returned `401`), and the home route redirected to `/login`. The local storefront server and temporary RDS tunnel were stopped after the checks.
- A later persistence and refresh check confirmed that the signed-in account remained available after stopping and restarting the Next.js process. After the access-token lifetime had elapsed, two tabs reloaded at the same time. The first `/api/auth/session` request took 291 ms and completed with `204`; the waiting request completed with `204` in 6 ms. Both tabs still showed `Sign out`, consistent with one refresh followed by use of the replacement cookie. The logs contained route names and timings only, not token values.
- In a dev Auth replay check, the server read the refresh token only from the encrypted cookie, revoked it, and immediately retried the same token. Auth rejected the replay as `invalid_grant`; the test returned only `revoked_replay_rejected`, cleared the cookie, and a visit to `/` redirected to `/login`. The temporary test route and page were removed after the check.
- A browser runtime check after signup found no token material in `localStorage` or `sessionStorage`, and JavaScript could not read `gootip_session`. `POST /api/auth/session` returned `204` with an empty body; the user-role Core probe returned `403` with a 12-byte body. Neither body contained token material. Source review confirmed the email handler returns only a redirect and the callback sends tokens only in the encrypted `HttpOnly` cookie. Server logs showed route names, status codes, and timings without token values.
- A dev expiry probe captured the access JWT in Next.js process memory and waited past its recorded expiry. The probe sent that JWT directly to the read-only Core catalog endpoint, which returned `401`. The temporary route cleared its in-memory token after the request; the dev session was then signed out and the browser returned to `/login`.
- A wrong-audience probe used Better Auth's server-only signer with the active Auth dev key to create a five-minute JWT carrying the dev issuer and a different audience. Its RS256 signature was verified against Auth dev's public JWKS, and its issuer and expiry were checked before sending it to the read-only Core catalog endpoint. Core dev returned `401`. The token was kept in process memory and never logged; no OAuth client, resource, user, or database record was created, and deployed configuration was not changed. The private RDS tunnel was stopped after the probe.
- Final local verification passed: storefront lint, format check, TypeScript, and production build; Auth lint, format check, typecheck, and build; and the Auth test suite (`252` passed, `23` skipped). Database integration tests were skipped because no local runtime test database was configured.
- The isolated Auth/Core tests cover refresh-token replay rejection and expired-JWT rejection; cross-instance refresh and role claims were exercised locally. Changing API Gateway's audience intentionally rejects legacy tokens with the previous `gootip-auth-dev` audience.

## Implementation plan

1. **Verify the dev contract.** Inspect the Auth API Gateway routes, current issuer and audience, Better Auth versions, and the protected Core route. Define the exact local and dev callback allowlists and use a fixed first-party client. Record the cookie format, server-only key configuration, and how the OAuth issuer, audience, and role reach Core. Define how refresh requests are serialized across tabs and how waiting requests use the updated cookie across Next.js instances. Verify the design with the installed provider version before the dev rollout.
2. **Enable Better Auth's OAuth provider locally.** Update `gootip-auth/src/auth/auth.ts` and the Auth configuration and route contracts for the provider, its reviewed additive schema migration, metadata, and client registration. Confirm the OAuth authorization code and refresh grants work against the local Auth database before changing dev. Configure trusted origins and explicit callback URIs with PKCE. [Better Auth OAuth Provider](https://better-auth.com/docs/plugins/oauth-provider)
3. **Route the existing forms through the server.** Add the Next.js auth Route Handlers under `gootip-front/src/app/api/auth/` and keep provider calls in a server-only module. Wire `src/modules/app/login.tsx` and `src/modules/app/signup.tsx` to continue the signed authorization request from the existing screens and exchange the callback code on the server. Set the storefront cookie after a successful exchange.
4. **Restore sessions and refresh JWTs.** Replace the in-memory-token navigation in `src/modules/app/auth-session.tsx` with server-side cookie checks. Route the protected Core probe through Next.js. When the JWT expires, refresh through Better Auth and replace both tokens in one `Set-Cookie` response. Waiting requests use the updated cookie. When the cookie or grant is invalid, return to `/login` and show `Session expired`.
5. **Wire account navigation and sign-out.** Update `src/components/layouts/top-bar.tsx` to show the appropriate account actions. Implement sign-out with a protected server-side POST that revokes the OAuth refresh grant and clears the cookie. Review CSRF protection on cookie-authenticated mutations, including refresh.
6. **Activate and verify in AWS dev.** Set Auth's OAuth resource and JWT audience, API Gateway's expected audience, and the trusted storefront origin together in the reviewed dev release. Review the legacy token endpoints and their retirement before the cutover. Verify the real provider from the local storefront and run the protected Core operation with the new OAuth JWT. [Dev release procedure](../../gootip-infra/README.md#manual-dev-release-candidate-publication-spec-11)

## Acceptance criteria

- [x] The local storefront signs in and registers test users through the existing screens against Gootip Auth in AWS `dev` over HTTPS.
- [x] Login and signup redirect to `/`. Invalid credentials show an inline error and do not create a storefront session.
- [x] A successful callback issues an authenticated-encrypted, host-only `gootip_session` with `HttpOnly`, `Secure`, `SameSite=Lax`, and `Path=/`. Browser runtime checks found no tokens in Web Storage or session/Core response bodies, JavaScript could not read the cookie, and source/log review found no token values in logs.
- [x] Reloading `/` keeps the user signed in across a Next.js restart using the cookie and configured key alone. A missing, expired, or tampered cookie redirects to `/login`.
- [x] With a short-lived JWT in an isolated test, an authenticated call after expiry succeeds through Better Auth's `refresh_token` grant. A subsequent refresh uses the replacement refresh token, and replaying the original token returns `invalid_grant`. Two tabs refreshed after dev access-token expiry without requiring another login. Cross-instance refresh coordination is covered by the isolated test; it was not repeated against the deployed dev storefront.
- [x] `Sign out` revokes the refresh grant and clears the cookie. Reloading the storefront requires login, and the revoked grant cannot refresh. The dev replay check confirmed Auth returned `invalid_grant` for the revoked token.
- [x] OAuth login requests the `profile` scope and retrieves the user's `name` from Auth UserInfo on the server. The name appears in the account dropdown; access and refresh tokens remain in the encrypted `HttpOnly` cookie.
- [x] An unregistered callback URI and a mismatched callback `state` are rejected. Cross-site requests cannot execute the cookie-authenticated sign-out mutation.
- [x] The read-only Core probe returned `200` in dev with an OAuth JWT for the signed-in privileged account, and `403` for a new default-role `user`. A valid user JWT returned `403`, an expired JWT returned `401`, and a validly signed, unexpired JWT with the wrong audience returned `401` through deployed dev. The probes create or modify no catalog data.
- [x] Frontend lint, format check, TypeScript, and build pass. Focused Auth and Core checks pass for changed code or contracts. Browser and API results are recorded without credentials or raw tokens.

## Decisions

- AWS `dev` is the highest target environment for this portfolio project. The local storefront and deployed dev checks use the dev provider over HTTPS.
- The storefront owns the login and signup screens. Better Auth owns the identity, OAuth grant, and token issuance.
- Storefront token handling is stateless on Next.js. The encrypted cookie carries both tokens and Next.js performs all token operations on the server.
- Use the OAuth Provider's rotating refresh tokens. The server performs the refresh and keeps both tokens away from browser JavaScript.
- Reuse one existing, read-only Core endpoint for the compatibility gate. This verifies the real authorization contract without adding catalog functionality.

## Risks

| Risk                                                                             | Mitigation                                                                                                                                                                                                                            |
| -------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| The local app and dev storefront use different callback URLs.                    | Register exact callbacks and verify the signed authorization request and callback `state`. Keep storefront cookies scoped to their own origins.                                                                                       |
| Concurrent requests present the same refresh token before the cookie is updated. | Serialize browser-initiated session checks with the same-origin Web Locks API; waiting tabs use the cookie set by the preceding response. Keep provider replay reuse disabled and verify across Next.js instances before dev rollout. |
| Existing Core authorizers accept a different issuer, audience, or role shape.    | Verify the contract before the dev rollout. Test allowed and denied requests through the real protected route.                                                                                                                        |
| Existing session JWTs could be confused with OAuth access tokens during cutover. | Review the legacy `/api/auth/token` and `set-auth-jwt` paths and the resource-server checks together before activation. [Better Auth JWT provider mode](https://better-auth.com/docs/plugins/jwt#oauth-provider-mode)                 |
| Cookie-authenticated actions receive requests from another site.                 | Validate the request origin and apply CSRF protection to state-changing storefront handlers.                                                                                                                                          |
