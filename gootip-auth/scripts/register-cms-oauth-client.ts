import 'dotenv/config';
import { execFileSync } from 'node:child_process';
import { stdin, stdout } from 'node:process';
import { createInterface } from 'node:readline/promises';

import { createAuth, createPostgresPool } from '../src/auth/auth.js';
import {
  CMS_CALLBACK,
  registerCmsOAuthClient,
} from '../src/auth/cms-oauth-client.js';
import { readEnv } from '../src/config/env.js';

const requiredLocalHosts = new Set(['127.0.0.1', 'localhost', '[::1]']);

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
  const env = readEnv();
  const authHost = new URL(env.BETTER_AUTH_URL).hostname;
  if (
    !requiredLocalHosts.has(authHost) ||
    !requiredLocalHosts.has(env.POSTGRES_DB_HOST)
  ) {
    throw new Error(
      'This command only supports a local Auth service and local PostgreSQL.',
    );
  }

  const pool = createPostgresPool(env);
  const auth = createAuth(env, pool);
  const readline = createInterface({ input: stdin, output: stdout });
  let adminToken = '';
  let adminPassword = '';
  try {
    const existing = await pool.query(
      `SELECT 1 FROM auth."oauthClient"
       WHERE EXISTS (
         SELECT 1 FROM jsonb_array_elements_text("redirectUris") AS redirect_uri(value)
         WHERE value = $1
       )
       LIMIT 1`,
      [CMS_CALLBACK],
    );
    if (existing.rowCount) {
      throw new Error(
        'The CMS callback is already registered; no client was created.',
      );
    }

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

    const client = await registerCmsOAuthClient(
      auth,
      env,
      new Headers({ authorization: `Bearer ${adminToken}` }),
    );
    if (
      client.redirect_uris.length !== 1 ||
      client.redirect_uris[0] !== CMS_CALLBACK ||
      client.token_endpoint_auth_method !== 'none' ||
      client.require_pkce !== true ||
      client.grant_types?.length !== 1 ||
      client.grant_types[0] !== 'authorization_code' ||
      client.resources?.length !== 1 ||
      client.resources[0] !== env.AUTH_OAUTH_RESOURCE ||
      client.client_secret
    ) {
      throw new Error(
        'The registered CMS client did not match the public PKCE configuration.',
      );
    }
    console.log(`CMS OAuth client registered: ${client.client_id}`);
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

run().catch(() => {
  console.error(
    'CMS OAuth client provisioning stopped. Review local Auth configuration and retry.',
  );
  process.exitCode = 1;
});
