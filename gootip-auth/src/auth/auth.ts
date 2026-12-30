import { readFileSync } from 'node:fs';

import { oauthProvider } from '@better-auth/oauth-provider';
import { betterAuth } from 'better-auth';
import { admin, bearer, jwt } from 'better-auth/plugins';
import { adminAc, userAc } from 'better-auth/plugins/admin/access';
import { Kysely, PostgresDialect } from 'kysely';
import { Pool } from 'pg';

import type { AppEnv } from '../config/env.js';
import { parseRateLimitRules } from '../config/env.js';
import {
  AUTH_CONTAINER_ORIGIN,
  CMS_LOCAL_ORIGINS,
} from './cms-oauth-client.js';
import {
  createCmsOtpSqsPublisher,
  type CmsOtpPublisher,
} from './cms-otp-publisher.js';
import { cmsOtpSchemaPlugin, createCmsOtpPlugin } from './cms-otp.js';
import {
  hasStaffOtp,
  legacyStaffClaims,
  requireStaffResource,
  staffOAuthClaims,
  staffRole,
  staffSessionFields,
  staffSessionPolicy,
  staffSignInPreparation,
} from './staff-otp-policy.js';

const THIRTY_DAYS_IN_SECONDS = 60 * 60 * 24 * 30;

const createPostgresSSL = (env: AppEnv) => {
  if (env.POSTGRES_SSL_MODE === 'disable') {
    return false;
  }

  if (!env.POSTGRES_CA_PATH) {
    throw new Error('POSTGRES_CA_PATH is required for verified TLS.');
  }

  return {
    ca: readFileSync(env.POSTGRES_CA_PATH, 'utf8'),
    rejectUnauthorized: true,
  };
};

/**
 * The PostgreSQL pool Better Auth uses. Exported so focused runtime checks can
 * close it deterministically instead of leaving an idle connection behind.
 */
export const createPostgresPool = (
  env: AppEnv,
  connectionTimeoutMillis?: number,
): Pool =>
  new Pool({
    host: env.POSTGRES_DB_HOST,
    port: env.POSTGRES_DB_PORT,
    // Validated `auth_runtime` credential applied by the Lambda loader
    // (or the local environment). Better Auth is the only database client.
    user: env.POSTGRES_DB_USER,
    password: env.POSTGRES_DB_PASSWORD,
    database: env.POSTGRES_DB_NAME,
    max: env.AUTH_PG_POOL_MAX,
    ...(connectionTimeoutMillis === undefined
      ? {}
      : {
          connectionTimeoutMillis: Math.max(
            1,
            Math.floor(connectionTimeoutMillis / 2),
          ),
          query_timeout: Math.max(1, Math.floor(connectionTimeoutMillis / 2)),
        }),
    idleTimeoutMillis: 10_000,
    ssl: createPostgresSSL(env),
  });

export interface AuthSigningSecret {
  version: number;
  value: string;
}

export const createAuthOptions = (
  env: AppEnv,
  cmsOtp?:
    | ReturnType<typeof cmsOtpSchemaPlugin>
    | ReturnType<typeof createCmsOtpPlugin>,
) => ({
  baseURL: env.BETTER_AUTH_URL,
  trustedOrigins: [env.FRONTEND_URL, ...env.ADDITIONAL_FRONTEND_URLS],
  ...(env.AUTH_OAUTH_RESOURCE ? { disabledPaths: ['/token'] } : {}),
  rateLimit: {
    enabled: env.AUTH_RATE_LIMIT_ENABLED === 'true',
    storage: 'database' as const,
    customRules: {
      ...parseRateLimitRules(env.AUTH_RATE_LIMIT_RULES),
      ...(cmsOtp && {
        '/two-factor/send-otp': { window: 60, max: 10 },
        '/two-factor/verify-otp': { window: 60, max: 20 },
      }),
    },
  },
  advanced: { ipAddress: { ipAddressHeaders: ['x-gootip-client-ip'] } },
  emailAndPassword: {
    enabled: true,
    requireEmailVerification: false,
  },
  ...(cmsOtp && { session: { additionalFields: staffSessionFields } }),
  plugins: [
    ...(env.AUTH_CMS_OTP_REQUIRED === 'true' ? [staffSignInPreparation()] : []),
    ...(cmsOtp ? [cmsOtp] : []),
    bearer(),
    ...(env.AUTH_CMS_OTP_REQUIRED === 'true' ? [staffSessionPolicy()] : []),
    admin({
      defaultRole: 'user',
      roles: { user: userAc, editor: userAc, admin: adminAc },
    }),
    jwt({
      ...(env.AUTH_OAUTH_RESOURCE ? { disableSettingJwtHeader: true } : {}),
      jwt: {
        issuer: env.BETTER_AUTH_URL,
        audience: env.JWT_AUDIENCE,
        expirationTime: '15m',
        definePayload: ({ user, session }) =>
          env.AUTH_CMS_OTP_REQUIRED === 'true'
            ? legacyStaffClaims(user, session)
            : { role: user.role ?? 'user' },
      },
      jwks: {
        keyPairConfig: {
          alg: 'RS256',
          modulusLength: 2048,
        },
        rotationInterval: THIRTY_DAYS_IN_SECONDS,
        gracePeriod: THIRTY_DAYS_IN_SECONDS,
      },
    }),
    ...(env.AUTH_OAUTH_RESOURCE
      ? [
          oauthProvider({
            loginPage: new URL('/login', env.FRONTEND_URL).href,
            signup: { page: new URL('/signup', env.FRONTEND_URL).href },
            consentPage: new URL('/consent', env.FRONTEND_URL).href,
            grantTypes: ['authorization_code', 'refresh_token'],
            accessTokenExpiresIn: 15 * 60,
            refreshTokenReuseInterval: 0,
            resources: [env.AUTH_OAUTH_RESOURCE],
            clientRegistrationDefaultResources: [env.AUTH_OAUTH_RESOURCE],
            allowInsecureRedirectUri: (url) =>
              (env.BETTER_AUTH_URL === `http://localhost:${env.PORT}` ||
                env.BETTER_AUTH_URL === AUTH_CONTAINER_ORIGIN) &&
              CMS_LOCAL_ORIGINS.some(
                (origin) =>
                  env.ADDITIONAL_FRONTEND_URLS.includes(origin) &&
                  url.href === `${origin}/auth/callback`,
              ),
            clientPrivileges: ({ user, session }) =>
              env.AUTH_CMS_OTP_REQUIRED === 'true'
                ? Boolean(
                    user &&
                    staffRole(user.role) === 'admin' &&
                    hasStaffOtp(user, session),
                  )
                : user?.role === 'admin',
            customAccessTokenClaims: ({ user }) => ({
              role:
                env.AUTH_CMS_OTP_REQUIRED === 'true'
                  ? (staffRole(user?.role) ?? 'user')
                  : (user?.role ?? 'user'),
            }),
            ...(env.AUTH_CMS_OTP_REQUIRED === 'true' && {
              postLogin: {
                page: new URL('/login', env.FRONTEND_URL).href,
                consentReferenceId: () => undefined,
                shouldRedirect: ({ user, session }) =>
                  Boolean(staffRole(user.role) && !hasStaffOtp(user, session)),
              },
              customTokenResponseFields: ({ user, verificationValue }) => {
                requireStaffResource(user, verificationValue?.query.resource);
                return {};
              },
              extensions: [staffOAuthClaims],
            }),
          }),
        ]
      : []),
  ],
});

export const createAuth = (
  env: AppEnv,
  pool: Pool = createPostgresPool(env),
  signingSecrets: AuthSigningSecret[] = [
    { version: 1, value: env.BETTER_AUTH_SECRET },
  ],
  cmsOtp?: CmsOtpPublisher | 'schema',
) => {
  const db = new Kysely<unknown>({ dialect: new PostgresDialect({ pool }) });
  const publish =
    typeof cmsOtp === 'function'
      ? cmsOtp
      : env.AUTH_CMS_OTP_QUEUE_URL &&
        createCmsOtpSqsPublisher(
          env.AUTH_CMS_OTP_QUEUE_URL,
          env.AUTH_CMS_OTP_SQS_ENDPOINT,
        );
  if (env.AUTH_CMS_OTP_REQUIRED === 'true' && !publish && cmsOtp !== 'schema') {
    throw new Error('CMS email OTP enforcement requires a delivery publisher.');
  }
  const plugin =
    cmsOtp === 'schema'
      ? cmsOtpSchemaPlugin()
      : publish
        ? createCmsOtpPlugin(db, publish)
        : undefined;

  return betterAuth({
    ...createAuthOptions(env, plugin),
    // Keep database initialization outside the metadata-only config factory.
    database: {
      db,
      type: 'postgres',
      schemaName: 'auth',
    },
    secret: signingSecrets.at(-1)?.value ?? env.BETTER_AUTH_SECRET,
    secrets: signingSecrets,
  });
};

export type AppAuth = ReturnType<typeof createAuth>;
