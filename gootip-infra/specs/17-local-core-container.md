# SPEC 17 — Run Core in a local Docker container

> **Status:** Implemented
> **Depends on:** [SPEC 13](13-shared-local-postgresql.md), [SPEC 16](16-local-auth-container.md)
> **Date:** 2026-12-26
> **Objective:** Run the Core API with shared local PostgreSQL through Docker Compose and reload the API when Core source files change.

## Scope

**In:**

- Add a Core development image and a `compose.core.yaml` override for the existing `gootip-local` project. Follow the Auth image's Alpine Node 24 and pinned pnpm setup.
- Bind-mount the Core source and keep Linux dependencies and generated development build output in dedicated Docker volumes.
- Preserve NestJS decorator metadata in the development runner so dependency injection and DTO validation work during live reload.
- Use `gootip-core/.env` at runtime. Connect to the existing `gootip` database and `core` schema at `postgres:5432` with `core_runtime` credentials.
- Publish Core on `127.0.0.1:3005` and use `http://core.gootip.localhost:3005` as its local origin. Support running it with PostgreSQL alone or alongside the Auth container and host-side storefront.
- Document Docker Compose as the preferred workflow and retain `pnpm dev` as the host entry point.

**Out of scope:**

- Changes to catalog routes, database schemas, migrations, or the shared PostgreSQL image and data volume.
- Changes to JWT validation, trusted API Gateway authorizer context, Auth, CMS, or storefront application code.
- Production images, AWS deployment, Lambda packaging, and public port bindings.

## Data model

Core reuses the `core` schema and the Compose project's `postgres_data` volume.
The `core_node_modules` and `core_dist` volumes hold development dependencies
and generated JavaScript respectively. Neither volume stores application data.

## Implementation plan

1. Update `gootip-core/package.json` and add `gootip-core/scripts/dev.mjs` so `pnpm dev` uses the existing TypeScript compiler and Node watcher. Compile with `tsconfig.build.json` before starting the server, then watch for source changes and restart the server from the emitted JavaScript. Preserve decorator metadata, surface build errors, and stop both watch processes when development stops. Verify the host command against a migrated local database before wiring it into Compose.
2. Add `gootip-core/Dockerfile.dev` and `gootip-core/Dockerfile.dev.dockerignore`. Use the current `.nvmrc` pin (`24.24.0` when this draft was written) on Alpine and the `packageManager` version in Core (`pnpm@12.14.0`). Follow the Auth image's non-root runtime and deny-by-default build context. Prepare writable mount targets for `node_modules` and `dist`.
3. Add `gootip-infra/compose.core.yaml`. Wait for the existing `postgres` service to be healthy. Read Core's `.env` and set `POSTGRES_DB_HOST=postgres`, `POSTGRES_DB_PORT=5432`, and `PORT=3001`. Mount source at `/app`, `core_node_modules` at `/app/node_modules`, and `core_dist` at `/app/dist`. Install with `pnpm install --frozen-lockfile` and start `pnpm dev`. Publish `127.0.0.1:3005:3001` and check `GET /api/health` inside the container.
4. Update the root `README.md`, `gootip-core/README.md`, `gootip-infra/README.md`, and `gootip-front/README.md`. Document initial bootstrap and migrations through SPEC 13, normal startup, logs, stopping only Core, restart after a lockfile change, recreating Core after an environment change, and freeing port `3005` before switching to a host process on that port. Include how to start both APIs and use `STOREFRONT_CORE_URL=http://core.gootip.localhost:3005` for the local storefront Core probe. Document the hosts entry `127.0.0.1 core.gootip.localhost` for host programs that cannot resolve the name. Explain that direct local requests to protected routes return `401` under Core's existing authorization contract.

Run from `gootip-infra/` after the SPEC 13 bootstrap and migrations.

```bash
docker compose --env-file local/postgres.env -f compose.local.yaml -f compose.core.yaml up --build --wait core
curl --fail http://core.gootip.localhost:3005/api/health
curl --fail 'http://core.gootip.localhost:3005/api/products?page=1&limit=20'
```

To start both APIs against the same PostgreSQL service, include both overrides.

```bash
docker compose --env-file local/postgres.env -f compose.local.yaml -f compose.auth.yaml -f compose.core.yaml up --build --wait auth core
```

## Acceptance criteria

- [x] The documented command starts Core against migrated PostgreSQL. From the host, `/api/health` and `/api/products?page=1&limit=20` at `http://core.gootip.localhost:3005` both return HTTP 200. The products route reads the existing catalog, and an invalid pagination value returns HTTP 400.
- [x] Editing an imported Core source file changes the HTTP response without rebuilding the image or recreating the container. The same `pnpm dev` entry point works on the host and keeps its default port `3001` when `PORT` is unset.
- [x] Core starts from the frozen lockfile with no host dependencies or build output. Container installs and rebuilds leave existing host dependencies, build files, and the lockfile intact.
- [x] Auth, Core, and the host-side storefront can run together on ports `3000`, `3005`, and `3001` respectively. The storefront's Node process resolves `core.gootip.localhost` to loopback and reaches `http://core.gootip.localhost:3005`. Direct requests to protected Core routes return HTTP 401.
- [x] Stopping or recreating Core preserves seeded catalog data and leaves the shared PostgreSQL and Auth containers running. PostgreSQL-only and Auth-only Compose workflows still start independently.
- [x] Core is published only on loopback. Local credentials are excluded from the image and build context. Startup uses the `core_runtime` role and applies no migrations.

Verification used the existing migrated local services for the combined run
and a disposable PostgreSQL project with a published fixture product for the
data preservation check. A request from the running Next.js process reached
Core at the documented loopback hostname. The container checks used Node
`24.24.0` and pnpm `12.14.0`. The host runner check used Node `24.22.1` and
confirmed live reload, compiler error reporting, and watcher shutdown.

## Decisions

- Use a separate Compose override so Core can run independently and combine with the existing Auth workflow.
- Use the `core.gootip.localhost` hostname alongside Auth's `auth.gootip.localhost` hostname. Keep port `3005` for Core because the storefront uses `3001` and already documents `3005` for Core.
- Compile the development build with TypeScript so NestJS receives the same decorator metadata it uses in the compiled server. Keep all other application entry points as they are.
- Use a database-backed public catalog request alongside the HTTP health check to verify Core's connectivity and controller wiring.

## Risks

| Risk                                                                             | Mitigation                                                                                                                      |
| -------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------- |
| A host process already uses port `3005`.                                         | Document switching between the Compose service and the host server on that port.                                                |
| Host-side Node cannot resolve `core.gootip.localhost`.                           | Document the loopback hosts entry and verify a request from the storefront's Node process.                                      |
| A source change is missed by Docker Desktop file watching.                       | Verify reload on the development host with a saved source edit. Document a fallback only if the default watcher misses changes. |
| PostgreSQL is healthy before the catalog schema exists.                          | Run the existing migrations explicitly and verify a catalog request.                                                            |
| The storefront's authenticated probe expects local Core to accept bearer tokens. | Document the existing direct HTTP `401` behavior and keep the API Gateway authorization contract intact.                        |
