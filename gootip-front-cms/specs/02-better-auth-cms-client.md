# SPEC 02 — Better Auth client for CMS sign-in and sign-out

> **Status:** Implemented
> **Depends on:** [CMS SPEC 01](01-vite-cms-login-and-shell.md) and [Storefront SPEC 04](../../gootip-front/specs/04-better-auth-persistent-session.md).
> **Date:** 2026-12-27
> **Objective:** Use the official Better Auth client for the CMS email sign-in and sign-out calls and cover the existing OAuth flow with regression tests.

## Scope

**In**

- Use `createAuthClient` from `better-auth/client` for email sign-in and Auth session sign-out. Pin Better Auth to the version used by `gootip-auth` when implementation starts and commit the CMS lockfile.
- Keep the CMS as a public OAuth client using Authorization Code with PKCE S256. Keep the existing authorization request, signed query, exact callback validation, token exchange, access-token claim checks, and role-based UI access.
- Add automated tests of the CMS OAuth and Auth session modules. Verify the integration in the local browser against the registered CMS client and existing Auth service.

**Out of scope**

- Changes to Auth provider configuration, OAuth client registration, trusted origins, storefront behavior, Core authorization, or deployment.
- A separate OAuth/OIDC client library, a backend for the CMS, and refresh-token or persistent-session support.

## Data model

This change introduces no data structures. The existing `gootip-cms-oauth-flow` session storage entry carries the PKCE verifier, state, and expiry until callback processing. The access token, role, and expiry live in the existing in-memory CMS session.

## Implementation plan

1. Add a focused `pnpm test` command to the CMS using Vitest, as used by `gootip-auth`. Add `test/cms-oauth.spec.ts` and `test/auth-session.spec.ts` covering the current network contract and result handling with stubbed HTTP responses. Keep these tests independent of live credentials and external services.
2. Add `src/lib/auth-client.ts` with a client initialized from `authConfig.authOrigin`. Configure credentialed requests and disable the client's automatic success redirects so the CMS can validate the callback and persist its PKCE state before navigating. Convert `src/lib/auth-session.ts` to `signOut()`, preserving its timeout and error contract.
3. In `src/lib/cms-oauth.ts`, replace the email sign-in request with `signIn.email()`. Pass the signed `oauth_query` explicitly and preserve its encoding and parameter order. Keep existing redirect validation, storage order, cache behavior, timeout, and user-facing error mapping. Keep the authorization and token requests on their existing paths and content types.
4. Run the regression tests through the real SDK with only HTTP stubbed. Run the CMS format, lint, TypeScript, and build checks. Verify the CMS at `http://cms.gootip.localhost:5173/login` against the local Auth Docker service with the existing public client and local fixtures. Keep fixture credentials and token values out of test output.

## Acceptance criteria

### Automated regression tests

- [x] Successful sign-in sends the original signed `oauth_query` with the credentials to `POST /api/auth/sign-in/email` and includes Auth cookies. The CMS returns the validated callback only after saving the matching PKCE state and verifier. The SDK never navigates on its own.
- [x] Invalid credentials, rate limiting, and Auth server errors retain their existing messages. Malformed responses and unexpected redirects fail closed without persisting a new flow.
- [x] The callback rejects missing or expired flow state, mismatched state or issuer, and unexpected callback URLs before sending a token request.
- [x] A valid callback sends the original PKCE verifier and exact redirect URI in the form-encoded request to `/api/auth/oauth2/token`. The request uses the public client ID. Repeated callback handling in the same page creates at most one token exchange.
- [x] The CMS sets the in-memory session only for a token response with the expected issuer and audience, a supported role, and a live expiry. Access tokens are absent from browser storage.
- [x] Sign-out sends a credentialed `POST /api/auth/sign-out`. An Auth error or timeout is surfaced to the calling code so the CMS can show its existing sign-out notice.

### Local integration and verification

- [x] An existing local `editor` and `admin` each reach Home after signing in through the browser. An existing local `user` returns to `/login` with the access-denied notice and its Auth session is ended.
- [x] Invalid credentials show an inline error. Signing out from Home returns to `/login` and ends the Auth session.
- [x] `pnpm test`, `pnpm format:check`, `pnpm lint`, `pnpm exec tsc --noEmit`, and `pnpm build` pass in `gootip-front-cms`.

## Decisions

- The official Better Auth client owns the email and session calls. The CMS owns the public-client OAuth transaction and validates the callback before navigation.
- The signed query is passed explicitly because the provider redirects to the storefront login URL and the CMS renders its own login page. The automatic `oauthProviderClient()` query forwarding applies when the signed query is already in the current page URL. [Better Auth sign-in flow](https://better-auth.com/docs/plugins/oauth-provider/sign-in-flow)
- The automated tests stub HTTP at the boundary so they exercise SDK request serialization and CMS response handling. The local browser check covers Auth cookies, CORS, and redirects with the real provider.

## Risks

| Risk                                                                         | Mitigation                                                                                                                                       |
| ---------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------ |
| The SDK redirects before the CMS stores the verifier or checks the callback. | Disable the SDK redirect plugin and assert callback validation and storage order in the success test.                                            |
| The SDK changes the signed query, HTTP error shape, or cookie mode.          | Assert the transmitted query, request credential mode, and error mapping through the actual SDK. Verify sign-in and sign-out against local Auth. |
