# Gootip Auth

Authentication backend built with Hono, Better Auth, and PostgreSQL. It exposes
the `/api/auth/*` contract without NestJS, Express, or TypeORM.

## Requirements

- Node.js 24 or newer
- pnpm 12.14.0
- Docker Compose for Auth and shared local PostgreSQL

## Local setup

Docker Compose is the preferred way to run Auth locally. It starts Auth with
shared PostgreSQL and reloads the server when you edit source files. You can
also [run Auth directly on the host](#run-auth-on-the-host) with `pnpm dev`.

### Run Auth in Docker

On a new checkout, prepare the local environment and run the SPEC 13 bootstrap
and migrations before starting Auth. The [Compose workflow](../gootip-infra/README.md#local-auth-in-docker-spec-16)
covers first-time setup, logs, stopping Auth, and applying dependency or
environment changes.

Once the database is initialized, stop any host Auth process using port `3000`
and run this from `gootip-infra/`.

```bash
docker compose --env-file local/postgres.env -f compose.local.yaml -f compose.auth.yaml up --build --wait auth
```

The container serves Auth at `http://auth.gootip.localhost:3000` and uses that
origin as its OAuth issuer. Compose reads `gootip-auth/.env` and sets the database
address to `postgres:5432`. Source edits reload through `pnpm dev`, and Docker
stores the Linux dependencies in the `auth_node_modules` volume.

### Run Auth on the host

If you are switching from Docker, stop the Compose `auth` service to release
port `3000`. Run these commands from `gootip-auth/`. Create `.env` from the
template if you are setting up Auth for the first time.

```bash
pnpm install
test -f .env || cp .env.template .env
```

Prepare `gootip-infra/local/postgres.env` using the [shared local PostgreSQL guide](../gootip-infra/README.md#shared-local-postgresql-spec-13). Set `POSTGRES_DB_PASSWORD` in the Auth `.env` to the local `AUTH_RUNTIME_PASSWORD` from that file. The API connects as `auth_runtime` and the shared migration command uses `auth_migrator`.

```bash
../gootip-infra/scripts/local_postgres.sh bootstrap
../gootip-infra/scripts/local_postgres.sh migrate
pnpm auth:check
pnpm dev
```

The server starts at `http://localhost:3000`. Better Auth is mounted at
`http://localhost:3000/api/auth`, and `GET /health` returns the service health.

`BETTER_AUTH_URL` is the public application origin, such as `http://localhost:3000`, and serves as the JWT issuer. Set it to the origin alone. `JWT_AUDIENCE` sets the JWT audience. `FRONTEND_URL` sets the primary CORS and trusted origin for Better Auth. For the [local storefront](../gootip-front/README.md#local-development) on port `3001`, set `FRONTEND_URL=http://localhost:3001`. `ADDITIONAL_FRONTEND_URLS` is an optional comma-separated list of exact additional origins. Add `http://cms.gootip.localhost:5173` to enable the local CMS.

### Local OAuth provider

Apply the reviewed Auth migrations through the shared local PostgreSQL
command before enabling the provider. Set `AUTH_OAUTH_RESOURCE` to the absolute
resource URI the OAuth client will request, such as `urn:gootip:core:local` for
isolated tests. The provider uses that URI as the OAuth access JWT audience.
With `AUTH_OAUTH_RESOURCE` unset, Auth retains the existing bearer flow.

OAuth mode exposes discovery at `/.well-known/openid-configuration` and
`/.well-known/oauth-authorization-server`. It issues tokens through
`/api/auth/oauth2/token` and disables the legacy `/api/auth/token` route and
`set-auth-jwt` header. To provision the confidential storefront client once,
call `registerStorefrontOAuthClient` from a trusted Auth process with an
authenticated Auth admin. The helper uses the exact callback built from
`FRONTEND_URL`, requires PKCE, and returns a generated client ID and secret.
Keep the secret in server-only configuration. Dynamic client registration is
disabled.

The [runtime integration suite](test/runtime-integration.spec.ts) exercises
registration and token exchange through the Auth app against disposable
PostgreSQL. Set `FRONTEND_URL=https://local.gootip:3001` for the OAuth storefront.
For the dev storefront, use `AUTH_OAUTH_RESOURCE=urn:gootip:core:dev` and the same
value for `JWT_AUDIENCE` and API Gateway's JWT audience. See [Front SPEC 04](../gootip-front/specs/04-better-auth-persistent-session.md).

### Local CMS OAuth client

For local CMS work, keep `FRONTEND_URL=http://localhost:3001` and add
`http://cms.gootip.localhost:5173` to `ADDITIONAL_FRONTEND_URLS`. Set both `AUTH_OAUTH_RESOURCE`
and `JWT_AUDIENCE` to the local Core resource URI before starting Auth. The
one-time `pnpm oauth:register-cms-local` command uses the configured local Auth
database, signs in an Auth administrator through Better Auth, and creates a
public client with callback `http://cms.gootip.localhost:5173/auth/callback`, PKCE, and
`openid profile` scopes. Without options, it stops if that callback is already
registered and prints only the public client ID after creating a client. Enter
the administrator password in the private terminal prompt.

The CMS uses the Better Auth session cookie to authorize in the background on
page reload and at access-token expiry. It requests `openid profile`, keeps
the Core access token in memory, and closes the Auth session on sign-out.
[CMS SPEC 04](../gootip-front-cms/specs/04-better-auth-silent-session.md)

Before running the command, follow [Local setup](#local-setup), copy
`.env.template` to `.env`, set `POSTGRES_DB_PASSWORD` to the local
`AUTH_RUNTIME_PASSWORD`, and make sure the local PostgreSQL service is running
with the Auth migrations applied. Keep `.env` private; the command reads it
from this package even when pnpm is invoked from another working directory.

After registration, set `VITE_CMS_OAUTH_CLIENT_ID` in
`gootip-front-cms/.env.local` to the public client ID and restart Auth if its
trusted origins changed. Run `pnpm dev` in `gootip-front-cms` to open the CMS
at [cms.gootip.localhost:5173](http://cms.gootip.localhost:5173).

For silent authorization, run [Auth in Docker](#run-auth-in-docker) at the
local same-site origin. Set this in `gootip-front-cms/.env.local` and restart
the CMS dev server.

```dotenv
VITE_AUTH_URL=http://auth.gootip.localhost:3000
```

For a host Auth process, use the same public origin as `BETTER_AUTH_URL` for
this workflow. Sign in again after switching issuers. A hosted CMS can use a
same-site Auth origin or proxy `/api/auth/*` through its own origin when
browser cookie policies require it. Preserve the configured issuer and exact
registered callback across that routing. [Better Auth cookie guidance](https://better-auth.com/docs/concepts/cookies#safari-itp-and-cross-domain-setups)

#### Verify silent CMS authorization

1. Start local Auth and Core, then open `http://cms.gootip.localhost:5173/login`.
   Sign in with a local editor fixture and open Categories. Use the private
   fixture credentials without copying passwords or tokens into logs.
2. Reload a Categories URL that includes a query and fragment. Confirm that
   the full URL stays in place and Categories loads. In the browser network
   panel, check for one background `authorize` request with `prompt=none`
   followed by one `token` request with `grant_type=authorization_code`.
3. Open a category form and enter a draft. Let the 15-minute access token
   expire, or shorten `expires_in` in the browser test harness for the
   initial token response. Confirm that Auth renews the access token while
   the form stays open and its draft remains in place. A browser check can
   intercept the save before Core receives it to avoid creating fixture data.
4. Sign out and open the protected URL again. Confirm that the CMS returns to
   `/login`. A local account with role `user` should see the access-denied
   notice after sign-in.

#### CMS email OTP plugin contract

The [CMS SPEC 05](../gootip-front-cms/specs/05-cms-email-otp.md) compatibility
check used `better-auth` and `@better-auth/oauth-provider` `1.7.20` with a
synthetic staff account and disposable PostgreSQL. The probe configured
`twoFactor` before the OAuth provider, a 600-second challenge cookie, and
six-digit OTPs with a five-minute lifetime and `storeOTP: 'encrypted'`.

1. Start `/oauth2/authorize` with `Accept: application/json` and retain the
   signed query from the login URL. The signed query has a ten-minute lifetime
   from OAuth initiation. Send it as `oauth_query` to `POST /sign-in/email`.
   An enrolled account gets `twoFactorRedirect: true`, an `otp` method, and
   a pending challenge cookie. The two-factor after hook deletes the initial
   session and clears `newSession` before downstream hooks run. During the
   challenge, `/get-session` returns `null` and silent authorization returns
   `login_required` without an authorization code.
2. Send `POST /two-factor/send-otp` with the pending cookie. The plugin writes
   the encrypted OTP before calling `sendOTP`. A rejected asynchronous
   `sendOTP` callback is logged by the plugin, while the endpoint still
   returns HTTP 200 with `{ "status": true }` and the challenge stays pending.
   The SQS integration needs to surface publication failure separately so
   the CMS can retry and report acceptance only after SQS accepts the job.
3. Send `POST /two-factor/verify-otp` with the cookie, code, and original
   `oauth_query`. Both OTP endpoints reject direct requests without a session
   or pending cookie. An incorrect code leaves the sign-in pending. A correct
   code creates a session before the OAuth after hook runs. The JSON redirect
   contains an authorization code at the original callback with the original
   state and Auth issuer. The original PKCE verifier exchanges that code for an
   access token.

These results describe an enrolled account on the credential sign-in path.
SPEC 05 adds the staff policy for existing sessions and privileged token
issuance across OAuth clients. [Better Auth two-factor plugin](https://better-auth.com/docs/plugins/2fa) · [Better Auth OAuth provider](https://better-auth.com/docs/plugins/oauth-provider)

The [CMS OTP integration suite](test/cms-otp.integration.spec.ts) exercises
the reviewed migrations and reads published fixture codes from an in-process
test mailbox. To run it, set `AUTH_CMS_OTP_TEST_DATABASE_URL` to the local
`gootip_local_admin` URL for a fresh, empty `gootip_test_cms_otp` database,
then run `pnpm test:integration:cms-otp`. Start [local Floci](../gootip-infra/README.md#local-floci-spec-18)
and set `AUTH_CMS_OTP_TEST_FLOCI=true` to exercise the actual SQS publisher
against a temporary standard queue. The queue message contains only `version`,
`type`, and `jobId`.

For host Auth, set `AUTH_CMS_OTP_QUEUE_URL` and use
`AUTH_CMS_OTP_SQS_ENDPOINT=http://127.0.0.1:4566` for Floci. For containerized
Auth, use `AUTH_CMS_OTP_SQS_ENDPOINT=http://floci:4566`. The emulator uses
explicit synthetic credentials. In AWS, Auth uses the runtime's AWS credentials
and the configured HTTPS queue URL. The sign-in response stays pending when
publication fails, and retries reuse the stored job ID until it expires.

For local staff enforcement, apply the reviewed Auth migrations through
`000006`, configure a delivery publisher, and set `AUTH_CMS_OTP_REQUIRED=true`
in Auth and `CORE_CMS_OTP_REQUIRED=true` in Core. A verified email is required
before staff can complete sign-in. Auth records OTP proof on the new session
and issues the `gootip_email_otp: email_otp` claim for privileged Core access.
Staff OAuth JWTs use a resource indicator. For staff refresh requests send the
resource explicitly. The storefront `user` flow keeps its existing grants.
Leave both switches disabled in AWS dev until CMS SPEC 06 verifies delivery.

#### Walk through CMS email OTP locally

1. Start [local Floci](../gootip-infra/README.md#local-floci-spec-18) and use a
   fresh, empty `gootip_test_cms_otp` database on loopback. Set
   `AUTH_CMS_OTP_TEST_DATABASE_URL` in the private terminal as described above.
   The suite applies the reviewed Auth migrations and creates synthetic users.
2. From `gootip-auth/`, run the suite with the Floci case enabled.

   ```bash
   AUTH_CMS_OTP_TEST_FLOCI=true pnpm test:integration:cms-otp
   ```

3. The suite retrieves fixture codes from the test mailbox in process and
   submits them to Auth. Check that password-only staff access stays pending,
   a verified session can renew silently, and sign-out or expiry requires a
   fresh sign-in. The Floci case reads the temporary queue and checks that
   only the opaque event fields were published.
4. For a browser walkthrough, use the [local CMS OAuth setup](#local-cms-oauth-client)
   and the local enforcement settings above. Use synthetic `admin` and `editor`
   accounts with verified addresses and a delivery path that gives those
   fixtures access to their codes. The in-process mailbox in this suite is
   scoped to the test runner. The browser walkthrough with actual email capture
   depends on the worker in CMS SPEC 06.

#### Recover staff access after loss of an inbox

1. An authorized administrator verifies the user's identity through an
   independent channel and confirms the replacement address with the user.
2. Update the address and verify ownership through the existing administrative
   workflow or a reviewed operator procedure. Pause recovery if ownership
   cannot be verified.
3. Revoke all existing Auth sessions and OAuth grants for the account. Include
   refresh tokens and confirm an old session cannot renew access. Account for
   the remaining lifetime of previously issued access JWTs before treating
   access as fully cut over.
4. Have the user complete a new password and email OTP sign-in. Confirm the new
   inbox receives the code and the resulting session can access the CMS with
   the expected role. Record the recovery outcome without copying credentials,
   verification codes, or tokens into the support record.

For the AWS dev producer check, follow the
[infrastructure runbook](../gootip-infra/README.md#aws-dev-cms-otp-producer-check).

## Authentication

Enabled features:

- Email and password registration and sign-in.
- Persistent cookie sessions.
- Bearer session tokens via `set-auth-token`.
- 15-minute JWTs for external services with an explicit `role` claim and user-ID `sub`.
- Better Auth Admin plugin: default `user`, catalog `editor`, and `admin` roles.
- PostgreSQL-backed JWKS using `RS256`.
- JWKS rotation and grace periods of 30 days.

Important endpoints:

| Method | Path                        | Purpose                                                         |
| ------ | --------------------------- | --------------------------------------------------------------- |
| `POST` | `/api/auth/sign-up/email`   | Register and create a session.                                  |
| `POST` | `/api/auth/sign-in/email`   | Sign in and create a session.                                   |
| `POST` | `/api/auth/sign-out`        | Revoke the current session.                                     |
| `GET`  | `/api/auth/get-session`     | Read the current session.                                       |
| `GET`  | `/api/auth/token`           | Issue a short-lived service JWT.                                |
| `GET`  | `/api/auth/jwks`            | Return public signing keys.                                     |
| `GET`  | `/api/auth/ok`              | Better Auth health response.                                    |
| `POST` | `/api/auth/change-password` | Change the current user's password with an active session.      |
| `POST` | `/api/auth/update-user`     | Update the current user's name or image with an active session. |

The Bearer plugin expects the session token returned in `set-auth-token`. The
JWT returned by `/token` is intended for external services and is verified with
the keys from `/jwks`; it does not replace Better Auth's session.

Registration accepts `name`, `email`, and `password` (8–128 characters). Login accepts `email`, `password`, and optional `rememberMe`. Email verification, password-reset delivery, and social sign-in require additional configuration.

Browser clients using cross-origin cookie sessions send `credentials: 'include'`. Bearer clients take the `set-auth-token` header from the successful registration or login response and send it as `Authorization: Bearer <session-token>` to session endpoints. The storefront uses this Bearer flow and fetches the service JWT from `/api/auth/token`.

```bash
curl -i http://localhost:3000/api/auth/sign-in/email \
  -H 'Content-Type: application/json' \
  -d '{"email":"ada@example.com","password":"example-password"}'

curl http://localhost:3000/api/auth/token \
  -H 'Authorization: Bearer <session-token>'
```

### Catalog roles and local users

Public registration assigns `user`; a supplied role is rejected. The Admin plugin
stores roles server-side. Only `admin` has user/session administration permissions;
`editor` has no Better Auth administration permissions and is authorized for
catalog operations by Core. Administrative endpoints such as
`POST /api/auth/admin/create-user` and `POST /api/auth/admin/set-role` require an
authorized Better Auth session, not the external service JWT. Do not expose
trusted server-side `auth.api.createUser` through an unauthenticated custom route.
JWTs include the role snapshot at issuance; changing a role does not invalidate
already issued 15-minute tokens. No role-management UI is added.

Apply the reviewed `000003-auth-admin-roles.sql` through the existing local
migration command, then run from `gootip-auth`:

```bash
pnpm local:seed-users
```

This creates `user@gootip.local`, `editor@gootip.local`, and `admin@gootip.local`
through Better Auth's trusted server API, which hashes passwords. It verifies
sign-in and JWT subject/role, then revokes the verification sessions. Random
passwords are stored only in ignored `.env.local-users.json`, created with mode
`0600`; never commit or paste it into logs. Reruns reuse those credentials and
never reset passwords or change roles for existing users. A mismatched existing
fixture or a lost credential file causes failure instead of overwriting users.
The command accepts only local `gootip` on port 5433 as `auth_runtime`, rejects
AWS secret references/Lambda execution, and does not migrate automatically.
These fixtures do not establish AWS Gateway authorization evidence or create AWS
users. Any AWS activation must first apply the reviewed migration and separately
establish its authorized initial-admin procedure.

### Private AWS initial administrator

After Auth migration `000003` has been applied and validated, the authorized
operator can run `pnpm bootstrap:admin` against the private tunnel. Start
`../gootip-infra/scripts/db_access.sh tunnel` in one terminal with profile
`gootip-db-operator`; in another, use the MFA-protected
`gootip-bootstrap-admin` profile. Supply only the exact existing Auth secret
ARNs and non-secret connection settings through these environment variables:

```bash
export AWS_PROFILE=gootip-bootstrap-admin
export GOOTIP_AUTH_ADMIN_RDS_HOST='<endpoint from db_access.sh info>'
export GOOTIP_AUTH_ADMIN_RDS_CA_PATH='<verified CA path from db_access.sh info>'
export GOOTIP_AUTH_ADMIN_TUNNEL_PORT=15432
export GOOTIP_AUTH_ADMIN_DB_NAME=gootip
export GOOTIP_AUTH_ADMIN_APP_SECRET_ARN='<existing gootip-auth-dev secret ARN>'
export GOOTIP_AUTH_ADMIN_DB_SECRET_ARN='<existing gootip-dev-auth-runtime secret ARN>'
export BETTER_AUTH_URL="$GOOTIP_DEV_API_URL"
export JWT_AUDIENCE=gootip-auth-dev
export FRONTEND_URL=http://localhost:3000
pnpm bootstrap:admin
```

The command rejects other profiles, secret ARNs, RDS hosts, issuers, and
audiences. It reads only those `AWSCURRENT` values into process memory, uses
`auth_runtime` with RDS CA and hostname verification, and requires a 32-character
password entered twice through a hidden terminal prompt. It creates no user if
another admin exists or the requested email already belongs to a non-admin;
rerunning for the same sole admin reports `no_changes` and never resets its
password. It verifies sign-in and revokes the check session. Close the tunnel
manually with Ctrl-C; retain the unique password only in the operator's password
manager.

On 2026-10-31 the authorized operator ran this command against the private dev
tunnel after `000003` was applied and validated. It reported
`Initial administrator created; sign-in verified and session revoked.` The
operator entered the email, name, and password privately; no identity or secret
value is recorded here. A rerun for that same sole administrator is expected to
report `no_changes` and never resets its password.

### Private AWS storefront OAuth client

`adminCreateOAuthClient` is server-only and returns the client secret once, so
do not call its Better Auth path over HTTP. After OAuth migration `000004` is
applied and validated, use the trusted provisioning command below. Keep
`../gootip-infra/scripts/db_access.sh tunnel` running in a separate terminal
under `gootip-db-operator`; run the command from this package in a second
terminal under the MFA-protected `gootip-bootstrap-admin` profile. Supply the
exact non-secret dev connection settings and existing secret ARNs:

```bash
export AWS_PROFILE=gootip-bootstrap-admin
export GOOTIP_AUTH_ADMIN_RDS_HOST='<endpoint from db_access.sh info>'
export GOOTIP_AUTH_ADMIN_RDS_CA_PATH='<verified CA path from db_access.sh info>'
export GOOTIP_AUTH_ADMIN_TUNNEL_PORT=15432
export GOOTIP_AUTH_ADMIN_APP_SECRET_ARN='<existing gootip-auth-dev secret ARN>'
export GOOTIP_AUTH_ADMIN_DB_SECRET_ARN='<existing gootip-dev-auth-runtime secret ARN>'
export GOOTIP_DEV_API_URL='<exact HTTPS Auth API origin>'
pnpm oauth:register-storefront
```

The command loads the existing Auth and `auth_runtime` secrets directly from
Secrets Manager into process memory, verifies the private RDS certificate and
hostname, and signs in the administrator through the in-process Auth runtime.
It creates one confidential client with the callback
`https://local.gootip:3001/api/auth/callback`, PKCE S256, and the
`urn:gootip:core:dev` resource. The administrator password is entered in a
hidden terminal prompt; the temporary Auth session is revoked before exit. The
client credentials are written to the ignored
`../gootip-front/.env.local` with mode `0600` and are never printed. If that
callback is already registered, the command stops without creating another
client; reconcile the existing client before retrying.

The storefront client requests `openid`, `profile`, and `offline_access` so the
server can read the account's display name from the OAuth UserInfo endpoint.
For an already registered client, first start the private tunnel as described
above, then run `pnpm oauth:enable-storefront-profile` in this package with the
`gootip-bootstrap-admin` profile. It changes only that client's allowed scope;
the client ID, secret, callback, and resource remain unchanged. The admin
password is entered in a hidden terminal prompt.

### Signing-secret rotation

The installed Better Auth `1.7.20` supports versioned `secrets` for encrypted
values and JWT verification. The Auth Lambda reads `AWSCURRENT` and
`AWSPREVIOUS` from the existing app-secret container and passes the current key
first, followed by retained previous keys. Signing-secret JSON uses this shape:

```json
{
  "BETTER_AUTH_SECRET": "<current secret>",
  "BETTER_AUTH_SECRET_VERSION": 2,
  "BETTER_AUTH_PREVIOUS_SECRETS": [
    { "version": 1, "value": "<previous secret>" }
  ]
}
```

Start at version `1` (omitting the version defaults to `1` for the initial
secret). Each rotation must increase the current version and preserve every
still-needed previous `{version, value}` entry in the new secret value;
Secrets Manager's `AWSPREVIOUS` stage supplies only the immediate previous
secret payload; it does not preserve the full key history across repeated
rotations. Carry forward all still-needed keys in
`BETTER_AUTH_PREVIOUS_SECRETS` before publishing each new current value. Before
rotating, verify privately that the current version is a positive integer, the
new version will be greater, every retained key has a unique lower version and
non-empty value, and the list is current-first/descending with no conflicts
against `AWSPREVIOUS`. Never paste secret values into review notes, logs, shell
history, or test output. The runtime validates shape and version consistency,
but cannot establish that an operator retained every key required by old data.
The Lambda fails closed on malformed or duplicate entries and conflicting key
versions rather than replacing the active Auth generation. Identical overlap
between the explicit history and `AWSPREVIOUS` is merged. Old signing keys
must remain available for as long as persisted encrypted values or JWTs need
them.

Better Auth signs its session cookie with the current secret, not the versioned
key list. After a successful rotation, browsers holding old signed session
cookies must sign in again; the rotation does not delete the corresponding
database session rows. Keep prior keys in the versioned list for encrypted
values and JWT verification. A controlled rollback must restore a matching
secret value/version and must not rely on moving a Lambda version alone.
Publishing a rollback value must use a new, higher
`BETTER_AUTH_SECRET_VERSION` and retain the required key history; do not move
`AWSCURRENT` backward as a substitute for recovery. See the SPEC 09 runbook in
`gootip-infra/README.md` for database-pair recovery, connection budget, and
deployment evidence boundaries.

## Database schema

Better Auth uses PostgreSQL's `auth` schema. The shared local database is
provisioned by `gootip-infra`; the API connects as `auth_runtime`, and the
explicit migration runner connects as `auth_migrator`. In AWS the `auth` schema
is provisioned by administration (SPEC 03); the migration role only needs to
create objects inside `auth`.

```bash
../gootip-infra/scripts/local_postgres.sh migrate
pnpm auth:check
```

Migrations are an explicit deployment step and never run during startup.

Local PostgreSQL uses `POSTGRES_SSL_MODE=disable`. AWS uses
`POSTGRES_SSL_MODE=verify-full` with the RDS CA bundle mounted at the path in
`POSTGRES_CA_PATH`; certificate and hostname verification remain enabled.

## Auth migration generation

Schema changes are generated against a disposable local database at the
previous committed schema state, reviewed, and committed as ordered SQL. The
reviewed SQL ledger — not the CLI — is the source of truth for what runs in
AWS.

### Installed tooling

| Component             | Version  | Notes                                                  |
| --------------------- | -------- | ------------------------------------------------------ |
| `better-auth` runtime | `1.7.20` | Exposes `better-auth/db/migration`.                    |
| `auth` CLI            | `1.7.20` | Exact match to the runtime; never `auth@latest`.       |
| Adapter               | Kysely   | `PostgresDialect` + `pg.Pool`, `schemaName: 'auth'`.   |
| PostgreSQL (local)    | `18`     | Shared `postgres:18-alpine` service in `gootip-infra`. |

For the Kysely adapter `auth generate` runs
`getMigrations(options, { throwOnUnsafe: false })` and then
`compileMigrations()`. It introspects the live database and emits only the
delta. `runMigrations()` executes statements one by one with no transaction,
which is why it is never used for AWS deployments.

### Reproducible experiment

Fixtures: an admin-owned `auth` schema, an `auth_migrator` login with
`CREATE` on `auth` only and no `CREATE` on `public`, an `auth_runtime` login
with admin-configured default DML privileges, and a `public.sentinel` table as
a cross-schema tripwire. The five auth tables were then populated with rows.

```bash
# Empty schema: initial SQL (official CLI, real configuration).
POSTGRES_DB_HOST=127.0.0.1 POSTGRES_DB_PORT=5544 \
  POSTGRES_DB_NAME=gootip_exp POSTGRES_DB_USER=auth_migrator \
  POSTGRES_DB_PASSWORD=... POSTGRES_SSL_MODE=disable \
  pnpm exec auth generate --config ./src/auth/auth.cli.ts --output out.sql -y

# Populated schema: re-run reports "Your schema is already up to date."
# Populated schema: additive user.additionalFields change produces only:
#   alter table "auth"."user" add column "nickname" text;
#   alter table "auth"."user" add column "referralCode" text;
#   create index "user_referralCode_idx" on "auth"."user" ("referralCode");
```

Observed:

- Initial generation creates `user`, `session`, `account`, `verification`, and
  `jwks`, three indexes, and `create schema if not exists "auth";`. Every
  statement targets `auth`; `public` is untouched. `jwks` is created by the
  active `jwt()` plugin, so plugin-provided tables are exercised.
- Re-running on the populated database is a no-op; it writes nothing.
- The additive change emits only `ADD COLUMN` and `CREATE INDEX` statements.
  Existing rows keep their values and the new columns stay `NULL`.
- Applying the reviewed SQL as `auth_migrator` succeeds, the objects are owned
  by `auth_migrator`, and `auth_runtime` receives the admin-configured DML
  grants.

### Unsafe-change diagnostics

Adding a required column without a default to a populated table is refused:

- `auth generate` prints
  `⚠ 1 change in this schema corrupts a populated database.` and prefixes the
  script with a `DO NOT RUN THIS SCRIPT` banner.
- `auth migrate` prints `The migration was refused, and nothing ran.`

A required migration must therefore be split into a reviewed nullable add, a
backfill, and a separate `NOT NULL` step.

### Limitations

- The CLI writes a timestamped `<ISO>.sql` filename by default. It does not
  create numbered migration files; ordering comes from the committed ledger.
- Generated SQL includes `create schema if not exists "auth";` whenever tables
  are created. That statement needs `CREATE` on the database, which the AWS
  migrator does not have. The reviewed initial migration drops it because
  administration provisions the `auth` schema first.
- Generation requires a live database and a local migration role. It is a
  developer operation, never a Lambda runtime operation.
- Unsafe-change detection covers required-column addition only. It is not a
  baseline-equivalence proof.

## Private AWS migration invocation

The auth migration runner is a separate private Lambda
(`gootip-dev-auth-migrations`) with its own execution role, security group,
managed log group, and ZIP (`migration-lambda.zip`). It is never invoked by the
auth API and never runs during startup.

### Artifact identity

```bash
pnpm build:migration-lambda
pnpm migration-lambda:zip
shasum -a 256 migrations/manifest.json
```

The `commit_sha` in the event must match the manifest's `commit_sha`.
`expected_manifest_sha256` is the SHA-256 of the exact `migrations/manifest.json`
bytes packaged in the ZIP; the handler compares it before any database access.
`expected_history_sha256` is the digest returned by a previous successful
invocation and is used to revalidate activation history.

### Aliases and operations

| Alias        | Allowed operations                 | Who may invoke                  |
| ------------ | ---------------------------------- | ------------------------------- |
| `deployment` | `validate`, `apply`                | Authorized deployment operator  |
| `baseline`   | `baseline_check`, `baseline_adopt` | Separate explicit authorization |

The handler derives the operation path from the invoked Lambda ARN, never from
the event. Unqualified, numeric-version, `$LATEST`, unknown-alias, and
wrong-alias invocations fail before Secrets Manager or database access. In dev,
the deployment role is granted `InvokeFunction` only on the `:deployment` alias;
invoking `:baseline` with that role is denied by IAM.

### Normal validation and application

```bash
aws lambda invoke \
  --function-name arn:aws:lambda:us-east-2:123456789012:function:gootip-dev-auth-migrations:deployment \
  --payload fileb://event.json \
  --cli-binary-format raw-in-base64-out \
  response.json
```

```json
{
  "operation": "validate",
  "run_id": "deploy-2026-10-19-1",
  "commit_sha": "<40-character lowercase commit>",
  "expected_manifest_sha256": "<manifest sha256>"
}
```

Run `validate` first. `pending_ids` lists reviewed SQL that would run and
`applied_ids` lists history already present. Then run `apply` with the same
correlation fields. A second `apply` returns `no_changes`; it does not duplicate
history or schema objects. After activation waits, run `validate` with the
digest from the applied result in `expected_history_sha256` to prove history did
not change.

Accept a result only when all of these hold:

- The invoke call has no `FunctionError`.
- `status` is `succeeded` or the expected `no_changes`.
- `manifest_sha256` equals the packaged manifest.
- `history_sha256` equals the expected digest for revalidation.
- `pending_ids` is empty for a completed apply.
- `error_code` is null.

HTTP 200 from Lambda is not migration success. A missing, malformed, or
unexpected response is a failure.

### SPEC 08 incremental migration evidence

On 2026-10-21, the reviewed v3 artifact contained migration
`000002-auth-rate-limit.sql`; the manifest SHA-256 was
`5794f1ab9089939b0a6e8998789a3123daacfc82cd7d9b1ab54dc239e0a8630c`, the ZIP
SHA-256 was `176bc7b4a8b22c6824487ee72fe54f9e1573a4ef2117a34de1aa9eeabf794548`,
and the Lambda `CodeSha256` was
`F2vHtKiyLGgkSH7nL+VPnhVzpO8hF6NN4aqe6r95RUg=`. Before apply, `validate`
reported `applied_ids: ["000001"]` and `pending_ids: ["000002"]`. `apply`
succeeded for `000002`; post-apply `validate` succeeded with both IDs applied,
no pending IDs, and history SHA-256
`b1039422517fae6f2a66a3262f41f47033e839f6ce7e62d1cbc2578682cc79e5`. The
`deployment` alias points to v3; `baseline` remains on v2.

On 2026-10-31, the reviewed v4 artifact contained migration
`000003-auth-admin-roles.sql`; the manifest SHA-256 was
`71d904de09d84ae8f99f48e49dea9a5d888ec8d4c7f3192a78ce19312718d158` and the local
`migration-lambda.zip` SHA-256 was
`9a37d5cc3acd99f5d36f13237691cf2437e0ecbb484ae088e1526cc740c85f3a` from commit
`91bb71fbb5312f8d4c3ea85d3bd460fdb601bbb5`. The `deployment` alias executed
version 4 for every invocation below. Pre-apply `validate` reported
`applied_ids: ["000001", "000002"]`, `pending_ids: ["000003"]`, and history
SHA-256 `b1039422517fae6f2a66a3262f41f47033e839f6ce7e62d1cbc2578682cc79e5`.
`apply` succeeded for `000003` only, with no `FunctionError` and no pending IDs.
Post-apply `validate` succeeded with all three IDs applied, no pending IDs, and
history SHA-256
`8e1500183e9e0c09bcc8cdd36232c1323b3dfcd70cada4c16062357c7bc5ab38`. The
deployed version `CodeSha256` was not read because `GootipTerraformDeploy` has no
`lambda:GetFunction` permission on that function; only the local ZIP digest is
recorded here.

### Baseline path

When the database already contains auth application objects without reliable
history, normal `apply` returns `baseline_approval_required` and changes
nothing. `baseline_check` compares the live structure with the reviewed initial
schema, and `baseline_adopt` records the approved history only after
revalidating checksum, fingerprint, and history digest under the lock. The
`baseline` alias is not reachable by the normal deployment role. Enabling an
operator invocation for it requires a separate reviewed authorization.

### Limits and concurrency

Configured dev limits: 512 MB memory, 600 s Lambda timeout, 10 s connect, 30 s
lock, 120 s statement, 300 s operation. Measured dev durations were under 0.5 s
per invocation plus Lambda init. The runner holds one dedicated connection and
an advisory lock keyed by database and schema. Do not run administrative
ownership/privilege reconciliation concurrently with `apply`. SPEC 11 must also
set workflow concurrency with `cancel-in-progress: false`; workflow concurrency
does not replace the database lock.

### Failure and recovery

- **Timeout or caller cancellation:** treat the result as unknown. Invoke
  `validate` through the `deployment` alias to reconcile committed history, then
  retry `apply` only if the packaged manifest is unchanged.
- **SQL failure:** that migration's transaction rolled back and later migrations
  did not run. Fix forward with a new reviewed migration; do not edit applied
  history.
- **Function error or malformed result:** do not assume rollback. Inspect the
  sanitized log report, then reconcile with `validate`.
- **Rollback:** there is no automatic schema rollback. Deploy application code
  compatible with the applied schema; destructive contract changes require a
  separately reviewed operation and backup evidence.
- **Restore:** use the private SPEC 02.2 snapshot/PITR procedure. Never add a
  public RDS endpoint to recover.
- **Backup evidence:** before destructive or unusually risky changes, verify a
  current recovery point through SPEC 02.2. Configured retention alone is not
  proof that a usable backup exists.

### Unsupported changes

The runner rejects transaction control, role switching, and nontransactional SQL
inside migration files. Out of scope: `CREATE INDEX CONCURRENTLY`, long
backfills, operations exceeding the 600 s Lambda limit, and destructive changes
that require a maintenance window.

### SPEC 11 handoff

SPEC 11 must invoke the exact published migration Lambda version, pass the
reviewed manifest digest and commit, verify `FunctionError`, status, digests,
and pending history, and block auth activation on failure or uncertainty. It
must not use `$LATEST`, an unqualified ARN, or the baseline alias. Migration
success must be revalidated after approval waits; changed history blocks
activation.

## Verification

```bash
pnpm test
pnpm typecheck
pnpm lint
pnpm format:check
pnpm build
pnpm build:lambda
pnpm lambda:zip
```

## AWS Lambda

`src/lambda.ts` uses the official `@hono/aws-lambda` adapter. At cold start it
optionally reads:

- `BETTER_AUTH_SECRET` from the JSON secret referenced by `SECRET_ARN`.
- The PostgreSQL runtime credential from the JSON secret referenced by
  `DB_RUNTIME_SECRET_ARN`: `username` must be `auth_runtime` and `password` is
  required. Both are applied to `POSTGRES_DB_USER` and `POSTGRES_DB_PASSWORD`
  before Better Auth is created.

The loader is fail-fast and never logs values: a missing secret, missing or
malformed JSON, a missing username or password, or a username other than
`auth_runtime` aborts initialization before Better Auth, the Hono app, or any
database connection exists. A `GetSecretValue` failure is replaced with a fixed
message that names only the environment variable (`SECRET_ARN` or
`DB_RUNTIME_SECRET_ARN`) and drops the cause, so the SDK error can never print
the secret ARN, the request payload, or a value. An existing
`BETTER_AUTH_SECRET` is preserved; the runtime secret is authoritative for the
database credential. The master secret is never part of the authentication
configuration.

The artifact contract is checked on the built ZIP:

```bash
pnpm build:lambda && pnpm lambda:zip
unzip -l lambda.zip                                                 # dist/lambda.mjs only
unzip -p lambda.zip dist/lambda.mjs | grep -c DB_MASTER_SECRET_ARN  # 0
unzip -p lambda.zip dist/lambda.mjs | grep -c DB_RUNTIME_SECRET_ARN # 1
```

The bundle is emitted as `dist/lambda.mjs`; the Lambda handler is
`dist/lambda.handler`. `pnpm lambda:zip` creates `lambda.zip` with that bundle.

## PostgreSQL integration checks

The auth integration suites use isolated databases and namespaced roles on the
shared local PostgreSQL server. Run the repository-wide serial integration
entry point instead of creating a test container:

```bash
../gootip-infra/scripts/local_postgres.sh integration
```

The runner serializes auth, core, and db-config integration tests and removes
only their exact test databases and roles. Unit tests remain available without
the shared server; the production credential loader is tested against its
fixed `auth_runtime` identity.
