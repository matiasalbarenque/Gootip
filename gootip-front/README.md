# Gootip Storefront

The `gootip-store` package uses Next.js 15, React 19, and Tailwind CSS v4. The coss UI components live in [`src/components/ui`](src/components/ui) and use `@base-ui/react` for behavior and accessibility. The `@coss` registry is configured in [`components.json`](components.json).

## Local development

Use the Node.js version in the root [`.nvmrc`](../.nvmrc) and pnpm 12.14.0. Follow the [Auth setup](../gootip-auth/README.md#local-setup) and set `FRONTEND_URL=https://local.gootip:3001` in the Auth service's `.env` when running Auth locally.

In this directory, install dependencies and add the Auth origin to `.env.local`:

```bash
pnpm install --frozen-lockfile
```

```dotenv
NEXT_PUBLIC_BETTER_AUTH_URL=http://localhost:3000
```

When using [Auth in Docker](../gootip-auth/README.md#run-auth-in-docker), set
this in `.env.local` instead.

```dotenv
NEXT_PUBLIC_BETTER_AUTH_URL=http://auth.gootip.localhost:3000
```

If host-side Node cannot resolve this origin, add the
[local hosts entry](../gootip-infra/README.md#auth-hostname-resolution). Restart
the storefront dev server after changing `.env.local` and sign in again after
switching issuers. When returning to the host Auth process, set the URL back to
`http://localhost:3000`.

To run Core alongside the host storefront, use the [Core and Auth Compose workflow](../gootip-infra/README.md#local-core-in-docker-spec-17). With Core in Docker, use `http://core.gootip.localhost:3005` for the local Core probe as shown below. If the storefront's Node process cannot resolve Core, add the [Core hosts entry](../gootip-infra/README.md#core-hostname-resolution). For a host Core process on port `3005`, stop the Core container first and use `http://localhost:3005`.

Set `NEXT_PUBLIC_BETTER_AUTH_URL` to the public Auth origin in the production build environment. Use the origin alone. The client appends `/api/auth`.

### HTTPS storefront for OAuth development

Map `local.gootip` to `127.0.0.1` in your machine's hosts file. Then run
these commands from `gootip-front` with [mkcert](https://github.com/FiloSottile/mkcert)
installed:

```bash
mkcert -install
mkdir -p certificates
mkcert -cert-file certificates/local.gootip.pem -key-file certificates/local.gootip-key.pem local.gootip
pnpm dev
```

Open [https://local.gootip:3001](https://local.gootip:3001). Set the Auth
provider's trusted frontend origin to `https://local.gootip:3001` and use
`https://local.gootip:3001/api/auth/callback` as the exact OAuth redirect URI
when configuring the storefront client.

Enable OAuth in `.env.local` after registering the confidential client in Auth:

```dotenv
STOREFRONT_ORIGIN=https://local.gootip:3001
STOREFRONT_OAUTH_RESOURCE=urn:gootip:core:local
STOREFRONT_OAUTH_CLIENT_ID=<registered-client-id>
STOREFRONT_OAUTH_CLIENT_SECRET=<registered-client-secret>
STOREFRONT_SESSION_KEY=<64-hex-characters>
STOREFRONT_CORE_URL=http://core.gootip.localhost:3005
```

Use `openssl rand -hex 32` to generate the session key. Keep the client secret
and session key in server environment variables. Use the same Auth issuer in
`NEXT_PUBLIC_BETTER_AUTH_URL` and the provider configuration, and the same
resource URI in `STOREFRONT_OAUTH_RESOURCE` and Auth's `AUTH_OAUTH_RESOURCE`.
The storefront cookie expires after seven days at most and is issued as a
browser-session cookie.

OAuth session checks use `POST /api/auth/session`. The browser holds the
`gootip-storefront-session` Web Lock until the response applies any replacement
cookie. The account menu sends `POST /api/auth/sign-out` under the same lock;
the server revokes the refresh token through Auth before clearing the cookie.
If Auth cannot confirm revocation, the browser cookie is still cleared and the
login page reports that remote revocation could not be confirmed. To check the
catalog authorization contract, complete the same locked session check and
then call `GET /api/auth/core-probe`. The probe calls
`GET /api/admin/products?page=1&limit=1` with the server-held JWT and reports
the authorization result without including catalog data in its response. The
probe can reach local Core at the configured origin. Direct local requests to
protected routes return `401` because Core requires trusted API Gateway
authorizer context.

For local HTTP development with the legacy bearer flow, run `pnpm dev:http`
with the OAuth client ID unset and use `FRONTEND_URL=http://localhost:3001` in Auth.

## Checks

```bash
pnpm lint
pnpm format:check
pnpm tsc --noEmit
pnpm build
```

Use `pnpm format` to apply formatting and `pnpm start` to serve the production build locally.

## Source layout

- [`src/app`](src/app) holds App Router routes and layouts.
- [`src/components`](src/components) holds shared UI and feature components.
- [`src/constants`](src/constants) holds shared constants, including environment validation.
- [`src/stores`](src/stores) contains Zustand stores. Shared types live in [`src/typings`](src/typings).
- The `@/*` alias resolves to `src/*`.
