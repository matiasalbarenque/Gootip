# SPEC 16 — Run Auth in a local Docker container

> **Status:** Implemented
> **Depends on:** [SPEC 13](13-shared-local-postgresql.md)
> **Date:** 2026-12-26
> **Objective:** Run the local Auth API and its existing PostgreSQL service with one Docker Compose command while preserving automatic reload when Auth source files change.

## Scope

**In:**

- Add a development image for Auth and a Compose override that adds an `auth` service to the existing `gootip-local` project.
- Bind-mount the host's `gootip-auth/` directory. Run the existing `pnpm dev` command in the container and keep Linux dependencies in a dedicated Docker volume.
- Connect Auth to the existing `postgres` service on the Compose network at `postgres:5432`, using the `gootip` database and `auth_runtime` role.
- Publish Auth on loopback port `3000` and use `http://auth.gootip.localhost:3000` as the public origin and OAuth issuer for the container workflow. Reuse the configured frontend origins, OAuth resource, and registered callback URLs.
- Point the local CMS and storefront at the same Auth origin when they use the container. Document local hostname resolution for host-side Node processes.
- Document first-time setup, normal start and stop, logs, dependency updates, and switching between the container and host process.

**Out of scope:**

- Containers for Core, the CMS, or the storefront.
- Changes to OAuth clients, trusted-origin policies, endpoints, database schemas, or migrations.
- AWS deployments, Lambda packaging, and changes to the PostgreSQL image or data volume.

## Data model

This spec introduces no application data structures. Auth continues using the existing database, OAuth registrations, and fixture accounts. The new `auth_node_modules` volume stores installed dependencies. PostgreSQL data stays in the existing `postgres_data` volume.

## Implementation plan

1. Add `gootip-auth/Dockerfile.dev` and `gootip-auth/Dockerfile.dev.dockerignore`. Match the Node version in the repository's `.nvmrc` and the pnpm version in Auth's `package.json`. Limit the build context to files needed for the image. The source bind mount and the Compose runtime environment supply the source and local configuration.
2. Add `gootip-infra/compose.auth.yaml` alongside `compose.local.yaml`. Configure the `auth` service to wait for PostgreSQL health, mount Auth source, mount `auth_node_modules` over the container's `node_modules`, install dependencies from the frozen lockfile, and run `pnpm dev`. Read `gootip-auth/.env` at runtime and override the database host and port for the Compose network. Bind host port `3000` to loopback and use the existing `GET /health` endpoint for the Auth health check.
3. Set the Compose Auth issuer through `BETTER_AUTH_URL=http://auth.gootip.localhost:3000`. Update the local issuer checks in `gootip-auth/src/auth/auth.ts` and `gootip-auth/scripts/register-cms-oauth-client.ts` to recognize the exact new local origin alongside the current one. Keep the explicit trusted frontend origin and exact callback checks for HTTP redirects.
4. Update `gootip-auth/README.md` and `gootip-infra/README.md` with the Compose workflow. For a new checkout, use the existing SPEC 13 bootstrap and migration commands first. For an initialized database, document the command below. Document how to inspect logs, stop only Auth, restart after a lockfile change, and recreate the container after an environment change. Include the need to release port `3000` before switching between the host process and Docker.
5. Document the matching local overrides `VITE_AUTH_URL` in the CMS and `NEXT_PUBLIC_BETTER_AUTH_URL` in the storefront. If host programs cannot resolve the hostname, document the hosts entry `127.0.0.1 auth.gootip.localhost`. Restart the frontends after editing their environment and sign in again after switching issuers.

Run from `gootip-infra/` after initial setup:

```bash
docker compose --env-file local/postgres.env -f compose.local.yaml -f compose.auth.yaml up --build --wait auth
```

## Acceptance criteria

- [x] The documented command starts Auth and the shared PostgreSQL service after the existing local bootstrap and migrations. `GET http://auth.gootip.localhost:3000/health` responds with HTTP 200 from the host.
- [x] A saved edit to an imported Auth source file triggers `tsx watch` inside the same container. A request observes the change without rebuilding the image or restarting Compose.
- [x] Auth installs from the frozen lockfile and starts with no host `node_modules`. Container installation leaves host dependencies and the lockfile intact.
- [x] An existing editor can sign in from the configured local CMS origin using the existing OAuth registration. OAuth discovery and the issued token report `http://auth.gootip.localhost:3000` as the issuer.
- [x] The host-side storefront can resolve and reach the custom Auth origin when its local environment points to the container.
- [x] Stopping and recreating Auth preserves the existing PostgreSQL volume, account, and OAuth client. The base Compose command and the existing host `pnpm dev` workflow still work.
- [x] Auth is published only on loopback. The development image and its build context exclude local credential files.

Verification used disposable Compose projects with synthetic users and OAuth
registrations. The host requests used an explicit loopback mapping for
`auth.gootip.localhost`, including within the storefront's Node process. For
normal development, use the [hosts entry](../README.md#auth-hostname-resolution)
if the hostname does not resolve on your machine.

## Decisions

- Use a separate Compose override so PostgreSQL-only workflows can use the base file with their existing configuration.
- Reuse `tsx watch` from `pnpm dev` so host and container development use the same reload mechanism.
- Use `http://auth.gootip.localhost:3000` as the local Auth origin over HTTP. The container reaches its database at `postgres:5432`.
- Use the existing explicit database setup commands so startup requires only the `auth_runtime` database credentials.

## Risks

| Risk                                                                  | Mitigation                                                                                               |
| --------------------------------------------------------------------- | -------------------------------------------------------------------------------------------------------- |
| A host Auth process already owns port `3000`.                         | Document switching modes and keep the expected issuer at a fixed port.                                   |
| Browsers resolve the custom hostname but host-side Node does not.     | Verify host resolution and document the loopback hosts entry.                                            |
| Docker Desktop fails to deliver a source file event.                  | Verify reload on the development host and document a fallback only if the default watcher misses events. |
| Installed dependencies become stale when the lockfile changes.        | Install from the frozen lockfile at startup and document restarting Auth after dependency changes.       |
| A new database passes its health check before the Auth schema exists. | Document SPEC 13 setup as a first-time prerequisite and verify a database-backed OAuth flow.             |
