import { execFileSync } from 'node:child_process';
import { readFile } from 'node:fs/promises';
import { stdin, stdout } from 'node:process';
import { createInterface } from 'node:readline/promises';
import { fileURLToPath } from 'node:url';

import {
  GetSecretValueCommand,
  SecretsManagerClient,
} from '@aws-sdk/client-secrets-manager';
import { Pool } from 'pg';
import { z } from 'zod';

import { createAuth } from '../src/auth/auth.js';
import { readEnv } from '../src/config/env.js';

const EXPECTED_ACCOUNT = '254234664925';
const RESOURCE = 'urn:gootip:core:dev';
const FRONTEND_URL = 'https://local.gootip:3001';
const CLIENT_SCOPE = 'openid profile offline_access';
const RDS_HOST = 'gootip-dev.cp2cquewkvhl.us-east-2.rds.amazonaws.com';
const LOCAL_PORT = 15432;

const required = (name: string) => {
  const value = process.env[name];
  if (!value) throw new Error(`Missing ${name}.`);
  return value;
};

const readSecret = async (client: SecretsManagerClient, arn: string) => {
  const response = await client.send(
    new GetSecretValueCommand({ SecretId: arn, VersionStage: 'AWSCURRENT' }),
  );
  if (!response.SecretString) throw new Error('Required secret unavailable.');
  return z
    .record(z.string(), z.unknown())
    .parse(JSON.parse(response.SecretString));
};

const hiddenPassword = async (prompt: string) => {
  if (!stdin.isTTY || !stdout.isTTY)
    throw new Error('Interactive terminal required.');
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
  if (process.env.AWS_PROFILE !== 'gootip-bootstrap-admin') {
    throw new Error('Use the gootip-bootstrap-admin profile.');
  }
  if (required('TF_VAR_aws_account_id') !== EXPECTED_ACCOUNT) {
    throw new Error('Unexpected AWS account.');
  }

  const configPath = fileURLToPath(
    new URL('../../gootip-front/.env.local', import.meta.url),
  );
  const config = new Map(
    (await readFile(configPath, 'utf8'))
      .split(/\r?\n/)
      .filter(Boolean)
      .map((line) => {
        const separator = line.indexOf('=');
        return [line.slice(0, separator), line.slice(separator + 1)];
      }),
  );
  const clientId = z
    .string()
    .min(1)
    .parse(config.get('STOREFRONT_OAUTH_CLIENT_ID'));
  const apiOrigin = z
    .url({ protocol: /^https$/ })
    .parse(required('GOOTIP_DEV_API_URL'));
  if (new URL(apiOrigin).pathname !== '/')
    throw new Error('Invalid Auth API origin.');

  const secretClient = new SecretsManagerClient({ region: 'us-east-2' });
  let pool: Pool | undefined;
  let auth: ReturnType<typeof createAuth> | undefined;
  let adminToken = '';
  let adminPassword = '';
  const readline = createInterface({ input: stdin, output: stdout });

  try {
    const [appSecret, dbSecret] = await Promise.all([
      readSecret(secretClient, required('TF_VAR_app_secret_arn')),
      readSecret(secretClient, required('TF_VAR_auth_runtime_secret_arn')),
    ]);
    const signingSecret = z
      .string()
      .min(32)
      .parse(appSecret.BETTER_AUTH_SECRET);
    const signingVersion = z.coerce
      .number()
      .int()
      .positive()
      .parse(appSecret.BETTER_AUTH_SECRET_VERSION ?? 1);
    const username = z.literal('auth_runtime').parse(dbSecret.username);
    const password = z.string().min(1).parse(dbSecret.password);
    const caPath = fileURLToPath(
      new URL(
        '../../gootip-infra/.db-access/rds-ca-bundle.pem',
        import.meta.url,
      ),
    );
    const ca = await readFile(caPath, 'utf8');
    pool = new Pool({
      host: '127.0.0.1',
      port: LOCAL_PORT,
      database: 'gootip',
      user: username,
      password,
      max: 1,
      connectionTimeoutMillis: 5_000,
      idleTimeoutMillis: 5_000,
      ssl: { ca, rejectUnauthorized: true, servername: RDS_HOST },
    });
    const env = readEnv({
      ...process.env,
      POSTGRES_DB_HOST: '127.0.0.1',
      POSTGRES_DB_PORT: String(LOCAL_PORT),
      POSTGRES_DB_NAME: 'gootip',
      POSTGRES_DB_USER: username,
      POSTGRES_DB_PASSWORD: password,
      POSTGRES_SSL_MODE: 'verify-full',
      POSTGRES_CA_PATH: caPath,
      BETTER_AUTH_SECRET: signingSecret,
      BETTER_AUTH_URL: apiOrigin,
      JWT_AUDIENCE: RESOURCE,
      AUTH_OAUTH_RESOURCE: RESOURCE,
      FRONTEND_URL,
      AUTH_PG_POOL_MAX: '1',
    });
    auth = createAuth(env, pool, [
      { version: signingVersion, value: signingSecret },
    ]);

    const email = z
      .email()
      .parse((await readline.question('Auth admin email: ')).trim());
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
    if (role.rows[0]?.role !== 'admin')
      throw new Error('Auth account is not an admin.');

    const updated = await auth.api.adminUpdateOAuthClient({
      headers: new Headers({ authorization: `Bearer ${adminToken}` }),
      body: {
        client_id: clientId,
        update: { scope: CLIENT_SCOPE },
      },
    });
    if (updated.client_id !== clientId || updated.scope !== CLIENT_SCOPE) {
      throw new Error('OAuth client scope verification failed.');
    }
    console.log(
      'Storefront client now allows openid, profile, and offline_access.',
    );
  } finally {
    adminPassword = '';
    if (auth && adminToken) {
      await auth.api
        .signOut({
          headers: new Headers({ authorization: `Bearer ${adminToken}` }),
        })
        .catch(() => undefined);
    }
    adminToken = '';
    await pool?.end();
    secretClient.destroy();
    readline.close();
  }
};

run().catch(() => {
  console.error(
    'Could not update the storefront OAuth scope; details omitted.',
  );
  process.exitCode = 1;
});
