import { execFileSync } from 'node:child_process';
import { stdin, stdout } from 'node:process';
import { createInterface } from 'node:readline/promises';
import { fileURLToPath } from 'node:url';

import { config as loadDotEnv } from 'dotenv';
import { ZodError } from 'zod';

import { createAuth, createPostgresPool } from '../src/auth/auth.js';
import {
  AUTH_CONTAINER_ORIGIN,
  CMS_CALLBACK,
  CMS_ORIGIN,
  getCmsOAuthPermissions,
  registerCmsOAuthClient,
} from '../src/auth/cms-oauth-client.js';
import { readEnv } from '../src/config/env.js';

const requiredLocalHosts = new Set(['127.0.0.1', 'localhost', '[::1]']);
let stage = 'local environment validation';

const safeErrorCode = (error: unknown) => {
  if (error instanceof ZodError) {
    const fields = [
      ...new Set(
        error.issues
          .map((issue) => issue.path[0])
          .filter(
            (field): field is string | number =>
              typeof field === 'string' || typeof field === 'number',
          )
          .map(String),
      ),
    ];
    return fields.length
      ? `INVALID_CONFIG_${fields.join('_')}`
      : 'INVALID_CONFIG';
  }
  if (typeof error !== 'object' || error === null) return 'UNCLASSIFIED';
  const code = 'code' in error ? error.code : undefined;
  const allowed = [
    'ECONNREFUSED',
    'ECONNRESET',
    'ETIMEDOUT',
    '28P01',
    '42501',
    '42P01',
    '42703',
    '23505',
  ];
  if (typeof code === 'string' && allowed.includes(code)) return code;
  if (
    'statusCode' in error &&
    typeof error.statusCode === 'number' &&
    error.statusCode >= 400 &&
    error.statusCode < 600
  ) {
    return `HTTP_${error.statusCode}`;
  }
  const safeMessages = new Set([
    'This command only supports a local Auth service and local PostgreSQL.',
    'The CMS callback is already registered; no client was created.',
    'The CMS callback is registered to more than one client; no client was updated.',
    'The existing client did not match the local CMS configuration.',
    'The authenticated account is not an Auth administrator.',
    'AUTH_OAUTH_RESOURCE must be set before registering the CMS client.',
    'The CMS origin must be present in ADDITIONAL_FRONTEND_URLS.',
    'The registered CMS client did not match the public PKCE configuration.',
    'The administrator password must be entered in a private terminal.',
  ]);
  if (error instanceof Error && safeMessages.has(error.message)) {
    return error.message;
  }
  return 'UNCLASSIFIED';
};

const hiddenPassword = async (prompt: string) => {
  if (!stdin.isTTY || !stdout.isTTY) {
    throw new Error(
      'The administrator password must be entered in a private terminal.',
    );
  }
  stdout.write(prompt);
  execFileSync('stty', ['-echo'], { stdio: 'inherit' });
  try {
    return await new Promise<string>((resolve, reject) => {
      const cleanup = () => {
        stdin.off('data', onData);
        stdin.off('error', onError);
      };
      const onData = (chunk: Buffer) => {
        cleanup();
        resolve(chunk.toString('utf8').replace(/[\r\n]+$/, ''));
      };
      const onError = (error: Error) => {
        cleanup();
        reject(error);
      };
      stdin.resume();
      stdin.once('data', onData);
      stdin.once('error', onError);
    });
  } finally {
    stdin.pause();
    execFileSync('stty', ['echo'], { stdio: 'inherit' });
    stdout.write('\n');
  }
};

const run = async () => {
  const enableRefresh = process.argv.includes('--enable-refresh');
  loadDotEnv({ path: fileURLToPath(new URL('../.env', import.meta.url)) });
  stage = 'local environment validation';
  const env = readEnv();
  stage = 'local-only configuration check';
  const authHost = new URL(env.BETTER_AUTH_URL).hostname;
  if (
    (!requiredLocalHosts.has(authHost) &&
      env.BETTER_AUTH_URL !== AUTH_CONTAINER_ORIGIN) ||
    !requiredLocalHosts.has(env.POSTGRES_DB_HOST)
  ) {
    throw new Error(
      'This command only supports a local Auth service and local PostgreSQL.',
    );
  }
  if (!env.AUTH_OAUTH_RESOURCE) {
    throw new Error(
      'AUTH_OAUTH_RESOURCE must be set before registering the CMS client.',
    );
  }
  if (!env.ADDITIONAL_FRONTEND_URLS.includes(CMS_ORIGIN)) {
    throw new Error(
      'The CMS origin must be present in ADDITIONAL_FRONTEND_URLS.',
    );
  }

  stage = 'local PostgreSQL and duplicate-callback check';
  const pool = createPostgresPool(env);
  const auth = createAuth(env, pool);
  const readline = createInterface({ input: stdin, output: stdout });
  let adminToken = '';
  let adminPassword = '';
  try {
    const existing = await pool.query<{ clientId: string }>(
      `SELECT "clientId" FROM auth."oauthClient"
       WHERE EXISTS (
         SELECT 1 FROM jsonb_array_elements_text("redirectUris") AS redirect_uri(value)
         WHERE value = $1
       )
       LIMIT 2`,
      [CMS_CALLBACK],
    );
    if (existing.rows.length > 1) {
      throw new Error(
        'The CMS callback is registered to more than one client; no client was updated.',
      );
    }
    const existingId = existing.rows[0]?.clientId;
    if (existingId && !enableRefresh) {
      throw new Error(
        'The CMS callback is already registered; no client was created.',
      );
    }

    stage = 'administrator sign-in';
    const email = (await readline.question('Auth admin email: ')).trim();
    adminPassword = await hiddenPassword('Auth admin password: ');
    const session = await auth.api.signInEmail({
      body: { email, password: adminPassword },
    });
    adminPassword = '';
    adminToken = session.token;

    const role = await pool.query<{ role: string }>(
      'SELECT role FROM auth."user" WHERE id = $1 LIMIT 1',
      [session.user.id],
    );
    if (role.rows[0]?.role !== 'admin') {
      throw new Error(
        'The authenticated account is not an Auth administrator.',
      );
    }

    const headers = new Headers({ authorization: `Bearer ${adminToken}` });
    const permissions = getCmsOAuthPermissions(enableRefresh);
    stage = existingId
      ? 'CMS refresh grant update'
      : 'OAuth client registration';
    if (existingId) {
      const existingClient = await auth.api.getOAuthClient({
        headers,
        query: { client_id: existingId },
      });
      const resources = await pool.query<{ resourceId: string }>(
        'SELECT "resourceId" FROM auth."oauthClientResource" WHERE "clientId" = $1',
        [existingId],
      );
      if (
        existingClient.client_name !== 'Gootip CMS' ||
        existingClient.redirect_uris.length !== 1 ||
        existingClient.redirect_uris[0] !== CMS_CALLBACK ||
        existingClient.token_endpoint_auth_method !== 'none' ||
        existingClient.require_pkce !== true ||
        resources.rows.length !== 1 ||
        resources.rows[0]?.resourceId !== env.AUTH_OAUTH_RESOURCE ||
        !existingClient.grant_types?.includes('authorization_code') ||
        !['openid profile', permissions.scope].includes(
          existingClient.scope ?? '',
        )
      ) {
        throw new Error(
          'The existing client did not match the local CMS configuration.',
        );
      }
    }
    const client = existingId
      ? await auth.api.adminUpdateOAuthClient({
          headers,
          body: { client_id: existingId, update: permissions },
        })
      : await registerCmsOAuthClient(auth, env, headers, enableRefresh);
    stage = 'public-client configuration verification';
    if (
      client.redirect_uris.length !== 1 ||
      client.redirect_uris[0] !== CMS_CALLBACK ||
      client.token_endpoint_auth_method !== 'none' ||
      client.require_pkce !== true ||
      client.scope !== permissions.scope ||
      client.grant_types?.length !== permissions.grant_types.length ||
      !permissions.grant_types.every((grant) =>
        client.grant_types?.includes(grant),
      ) ||
      (!existingId &&
        (!('resources' in client) ||
          client.resources?.length !== 1 ||
          client.resources[0] !== env.AUTH_OAUTH_RESOURCE)) ||
      client.client_secret
    ) {
      throw new Error(
        'The registered CMS client did not match the public PKCE configuration.',
      );
    }
    console.log(
      existingId
        ? `CMS OAuth refresh enabled: ${client.client_id}`
        : `CMS OAuth client registered: ${client.client_id}`,
    );
  } finally {
    adminPassword = '';
    if (adminToken) {
      await auth.api
        .signOut({
          headers: new Headers({ authorization: `Bearer ${adminToken}` }),
        })
        .catch(() => undefined);
    }
    adminToken = '';
    await pool.end();
    readline.close();
  }
};

run().catch((error: unknown) => {
  console.error(
    `CMS OAuth client provisioning stopped during ${stage}; code=${safeErrorCode(error)}.`,
  );
  process.exitCode = 1;
});
