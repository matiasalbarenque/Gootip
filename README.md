# Gootip

Gootip is a web storefront backed by a catalog API and an authentication service. This repository contains the application and its AWS infrastructure.

| Project                                               | What it does                                                               |
| ----------------------------------------------------- | -------------------------------------------------------------------------- |
| [Storefront](gootip-front/README.md)                  | Web app built with Next.js, React, and Tailwind CSS.                       |
| [Core API](gootip-core/README.md)                     | NestJS API for categories and products.                                    |
| [Auth API](gootip-auth/README.md)                     | Email registration, sign-in, and token issuance with Hono and Better Auth. |
| [Infrastructure](gootip-infra/README.md)              | Terraform, AWS deployment procedures, and shared local PostgreSQL.         |
| [Database administration](gootip-db-config/README.md) | Provisioning of PostgreSQL roles, schemas, and grants.                     |

## Start locally

Use the Node.js version in [`.nvmrc`](.nvmrc) and pnpm 12.14.0 for the JavaScript packages. Docker Compose is the preferred local workflow for PostgreSQL and both APIs.

1. Prepare local PostgreSQL credentials using the [shared database guide](gootip-infra/README.md#shared-local-postgresql-spec-13).
2. Follow the setup and migration commands to run [Core and Auth together](gootip-infra/README.md#local-core-in-docker-spec-17) or [Auth independently](gootip-infra/README.md#local-auth-in-docker-spec-16). Core uses port `3005` and Auth uses port `3000`.
3. Run the [storefront](gootip-front/README.md#local-development) on the host on port `3001` and configure its local API origins there.

### Follow local API logs

With the containers started, run these commands from the repository root.

```bash
./gootip-infra/scripts/local_logs.sh       # Auth and Core
./gootip-infra/scripts/local_logs.sh auth  # Auth only
./gootip-infra/scripts/local_logs.sh core  # Core only
```

The script shows the last 100 lines per service with timestamps and follows
new output, including warnings, errors, and hot-reload messages. Press
`Ctrl+C` to stop following. The containers keep running.

See the [Postman collection guide](gootip-infra/docs/postman-collection.md) for API examples and [`AGENTS.md`](AGENTS.md) for repository-wide development instructions.
