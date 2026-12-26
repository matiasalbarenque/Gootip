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

Use the Node.js version in [`.nvmrc`](.nvmrc) and pnpm 12.14.0 for the JavaScript packages. Docker Compose runs the shared PostgreSQL service locally.

1. Start PostgreSQL and apply migrations using the [local database guide](gootip-infra/README.md#shared-local-postgresql-spec-13).
2. Run Auth with [Docker Compose](gootip-auth/README.md#run-auth-in-docker), the preferred local workflow. Follow the [Core setup](gootip-core/README.md#local-server) if you also need the catalog API.
3. Follow the [storefront setup](gootip-front/README.md#local-development) to run the web app and connect it to Auth.

See the [Postman collection guide](gootip-infra/docs/postman-collection.md) for API examples and [`AGENTS.md`](AGENTS.md) for repository-wide development instructions.
