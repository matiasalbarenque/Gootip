# Gootip Storefront

The `gootip-store` package uses Next.js 15, React 19, and Tailwind CSS v4. The coss UI components live in [`src/components/ui`](src/components/ui) and use `@base-ui/react` for behavior and accessibility. The `@coss` registry is configured in [`components.json`](components.json).

## Local development

Use the Node.js version in the root [`.nvmrc`](../.nvmrc) and pnpm 12.14.0. Follow the [Auth setup](../gootip-auth/README.md#local-setup) and set `FRONTEND_URL=http://localhost:3001` in the Auth service's `.env` if you use the frontend port below.

In this directory, install dependencies and add the Auth origin to `.env.local`:

```bash
pnpm install --frozen-lockfile
```

```dotenv
NEXT_PUBLIC_BETTER_AUTH_URL=http://localhost:3000
```

Run `pnpm dev --port 3001` and open `/login` to sign in or `/signup` to create an account at `http://localhost:3001`. If you run Core alongside the storefront, start Core on another port, for example `PORT=3005 pnpm dev` from `gootip-core`.

Set `NEXT_PUBLIC_BETTER_AUTH_URL` to the public Auth origin in the production build environment. Use the origin alone. The client appends `/api/auth`.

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
