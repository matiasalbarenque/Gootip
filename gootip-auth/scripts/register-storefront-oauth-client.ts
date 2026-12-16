import { execFileSync } from 'node:child_process';
import { randomBytes } from 'node:crypto';
import { chmod, readFile, rename, unlink, writeFile } from 'node:fs/promises';
import { stdin, stdout } from 'node:process';
import { createInterface } from 'node:readline/promises';

import {
  GetSecretValueCommand,
  SecretsManagerClient,
} from '@aws-sdk/client-secrets-manager';
import { Pool } from 'pg';
import { z } from 'zod';

import { createAuth } from '../src/auth/auth.js';
import { registerStorefrontOAuthClient } from '../src/auth/storefront-oauth-client.js';
import { readEnv } from '../src/config/env.js';

const DEV_RESOURCE = 'urn:gootip:core:dev';
const FRONTEND_URL = 'https://local.gootip:3001';
const AUTH_APP_SECRET_ARN = z
  .string()
  .regex(
    /^arn:aws:secretsmanager:us-east-2:[0-9]{12}:secret:gootip-auth-dev-[A-Za-z0-9]{6}$/,
  );
const AUTH_DB_SECRET_ARN = z
  .string()
  .regex(
    /^arn:aws:secretsmanager:us-east-2:[0-9]{12}:secret:gootip-dev-auth-runtime-[A-Za-z0-9]{6}$/,
  );
const secretObject = z.record(z.string(), z.unknown());

const required = (name: string): string => {
  const value = process.env[name];
  if (!value) throw new Error(`${name} is required.`);
  return value;
};

const readSecret = async (client: SecretsManagerClient, arn: string) => {
  const output = await client.send(
    new GetSecretValueCommand({ SecretId: arn, VersionStage: 'AWSCURRENT' }),
  );
  if (!output.SecretString)
    throw new Error('A required current secret is unavailable.');
  return secretObject.parse(JSON.parse(output.SecretString));
};

const promptHidden = async (
  readline: ReturnType<typeof createInterface>,
  label: string,
) => {
  if (!stdin.isTTY || !stdout.isTTY) {
    throw new Error(
      'The administrator password must be entered in a private terminal.',
    );
  }

  readline.pause();
  stdout.write(label);
  let echoDisabled = false;
  try {
    execFileSync('stty', ['-echo'], { stdio: 'inherit' });
    echoDisabled = true;
    return await new Promise<string>((resolve, reject) => {
      const cleanup = () => {
        stdin.off('data', onData);
        stdin.off('error', onError);
        process.off('SIGINT', onInterrupt);
      };
      const onData = (chunk: Buffer) => {
        cleanup();
        resolve(chunk.toString('utf8').replace(/[\r\n]+$/, ''));
      };
      const onError = (error: Error) => {
        cleanup();
        reject(error);
      };
      const onInterrupt = () => {
        cleanup();
        reject(new Error('Password entry cancelled.'));
      };
      stdin.resume();
      stdin.once('data', onData);
      stdin.once('error', onError);
      process.once('SIGINT', onInterrupt);
    });
  } finally {
    stdin.pause();
    if (echoDisabled) {
      execFileSync('stty', ['echo'], { stdio: 'inherit' });
      stdout.write('\n');
    }
    readline.resume();
  }
};

const safeErrorCode = (error: unknown) => {
  if (typeof error !== 'object' || error === null) return 'UNCLASSIFIED';
  const code = 'code' in error ? error.code : undefined;
  const allowed = [
    'ECONNREFUSED',
    'ECONNRESET',
    'ETIMEDOUT',
    '28P01',
    '42501',
    '23505',
    '42P01',
    '42703',
    'ERR_TLS_CERT_ALTNAME_INVALID',
    'CERT_HAS_EXPIRED',
    'UNABLE_TO_VERIFY_LEAF_SIGNATURE',
  ];
  if (typeof code === 'string' && allowed.includes(code)) return code;
  const statusCode = 'statusCode' in error ? error.statusCode : undefined;
  return typeof statusCode === 'number' && statusCode >= 400 && statusCode < 600
    ? `HTTP_${statusCode}`
    : 'UNCLASSIFIED';
};

const writeStorefrontConfig = async (
  path: string,
  values: Record<string, string>,
) => {
  const current = new Map(
    (await readFile(path, 'utf8'))
      .split(/\r?\n/)
      .filter(Boolean)
      .map((line) => {
        const separator = line.indexOf('=');
        return [line.slice(0, separator), line.slice(separator + 1)];
      }),
  );
  const sessionKey = current.get('STOREFRONT_SESSION_KEY');
  current.set(
    'STOREFRONT_SESSION_KEY',
    sessionKey && /^[\da-f]{64}$/i.test(sessionKey)
      ? sessionKey
      : randomBytes(32).toString('hex'),
  );
  for (const [key, value] of Object.entries(values)) current.set(key, value);
  const output =
    [...current]
      .map(
        ([key, value]) =>
          `${key}=${/^[\w./:-]+$/.test(value) ? value : JSON.stringify(value)}`,
      )
      .join('\n') + '\n';
  const temporary = `${path}.${process.pid}.tmp`;
  try {
    await writeFile(temporary, output, { mode: 0o600, flag: 'wx' });
    await chmod(temporary, 0o600);
    await rename(temporary, path);
    await chmod(path, 0o600);
  } catch (error) {
    await unlink(temporary).catch(() => undefined);
    throw error;
  }
};

let stage = 'profile verification';

const run = async () => {
  if (process.env.AWS_PROFILE !== 'gootip-bootstrap-admin') {
    throw new Error('Use the MFA-protected gootip-bootstrap-admin profile.');
  }

  const readline = createInterface({ input: stdin, output: stdout });
  const secretClient = new SecretsManagerClient({ region: 'us-east-2' });
  let pool: Pool | undefined;
  let auth: ReturnType<typeof createAuth> | undefined;
  let adminToken = '';
  let adminPassword = '';
  let clientCreated = false;
  try {
    stage = 'connection configuration';
    const expectedAccount = z
      .string()
      .regex(/^[0-9]{12}$/)
      .parse(required('TF_VAR_aws_account_id'));
    const rdsHost = z
      .string()
      .regex(/^gootip-dev\.[a-z0-9]+\.us-east-2\.rds\.amazonaws\.com$/)
      .parse(required('GOOTIP_AUTH_ADMIN_RDS_HOST'));
    const caPath = required('GOOTIP_AUTH_ADMIN_RDS_CA_PATH');
    const appSecretArn = AUTH_APP_SECRET_ARN.parse(
      required('GOOTIP_AUTH_ADMIN_APP_SECRET_ARN'),
    );
    const dbSecretArn = AUTH_DB_SECRET_ARN.parse(
      required('GOOTIP_AUTH_ADMIN_DB_SECRET_ARN'),
    );
    if (
      [appSecretArn, dbSecretArn].some(
        (arn) => arn.split(':')[4] !== expectedAccount,
      )
    ) {
      throw new Error(
        'Secret references must belong to the configured dev account.',
      );
    }
    const localPort = z.coerce
      .number()
      .int()
      .min(1)
      .max(65535)
      .parse(required('GOOTIP_AUTH_ADMIN_TUNNEL_PORT'));
    const apiOrigin = z
      .url({ protocol: /^https$/ })
      .parse(required('GOOTIP_DEV_API_URL'));
    if (
      new URL(apiOrigin).pathname !== '/' ||
      new URL(apiOrigin).search ||
      new URL(apiOrigin).hash
    ) {
      throw new Error(
        'GOOTIP_DEV_API_URL must be the exact HTTPS Auth API origin.',
      );
    }

    stage = 'AWS secret reads';
    const [appSecret, dbSecret] = await Promise.all([
      readSecret(secretClient, appSecretArn),
      readSecret(secretClient, dbSecretArn),
    ]);
    const signingSecret = z
      .string()
      .min(32)
      .parse(appSecret.BETTER_AUTH_SECRET);
    const signingVersion = z.coerce
      .number()
      .int()
      .min(1)
      .parse(appSecret.BETTER_AUTH_SECRET_VERSION ?? 1);
    const username = z.literal('auth_runtime').parse(dbSecret.username);
    const password = z.string().min(1).parse(dbSecret.password);
    const env = readEnv({
      ...process.env,
      POSTGRES_DB_HOST: '127.0.0.1',
      POSTGRES_DB_PORT: String(localPort),
      POSTGRES_DB_NAME: 'gootip',
      POSTGRES_DB_USER: username,
      POSTGRES_DB_PASSWORD: password,
      POSTGRES_SSL_MODE: 'verify-full',
      POSTGRES_CA_PATH: caPath,
      BETTER_AUTH_SECRET: signingSecret,
      BETTER_AUTH_URL: apiOrigin,
      JWT_AUDIENCE: DEV_RESOURCE,
      AUTH_OAUTH_RESOURCE: DEV_RESOURCE,
      FRONTEND_URL,
      AUTH_PG_POOL_MAX: '1',
    });
    pool = new Pool({
      host: '127.0.0.1',
      port: localPort,
      database: 'gootip',
      user: username,
      password,
      max: 1,
      connectionTimeoutMillis: 5_000,
      idleTimeoutMillis: 5_000,
      ssl: {
        ca: await readFile(caPath, 'utf8'),
        rejectUnauthorized: true,
        servername: rdsHost,
      },
    });

    stage = 'pre-existing client check';
    const callback = `${FRONTEND_URL}/api/auth/callback`;
    const existing = await pool.query(
      `SELECT 1 FROM auth."oauthClient"
       WHERE EXISTS (
         SELECT 1 FROM jsonb_array_elements_text("redirectUris") AS redirect_uri(value)
         WHERE value = $1
       )
       LIMIT 1`,
      [callback],
    );
    if (existing.rowCount) {
      throw new Error(
        'A client with the storefront callback already exists; reconcile before retrying.',
      );
    }
    const envPath = '../gootip-front/.env.local';
    await chmod(envPath, 0o600);
    await readFile(envPath, 'utf8');

    stage = 'Auth initialization';
    auth = createAuth(env, pool, [
      { version: signingVersion, value: signingSecret },
    ]);
    const email = z
      .email()
      .parse((await readline.question('Auth admin email: ')).trim());
    stage = 'private admin password input';
    adminPassword = await promptHidden(readline, 'Auth admin password: ');
    stage = 'admin sign-in';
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
      throw new Error(
        'The authenticated account is not an Auth administrator.',
      );

    stage = 'OAuth client registration';
    const client = await registerStorefrontOAuthClient(
      auth,
      env,
      new Headers({ authorization: `Bearer ${adminToken}` }),
    );
    clientCreated = true;
    const clientSecret = z.string().min(1).parse(client.client_secret);
    stage = 'local storefront configuration';
    await writeStorefrontConfig(envPath, {
      NEXT_PUBLIC_BETTER_AUTH_URL: apiOrigin,
      STOREFRONT_ORIGIN: FRONTEND_URL,
      STOREFRONT_OAUTH_RESOURCE: DEV_RESOURCE,
      STOREFRONT_OAUTH_CLIENT_ID: client.client_id,
      STOREFRONT_OAUTH_CLIENT_SECRET: clientSecret,
      STOREFRONT_CORE_URL: apiOrigin,
    });
    console.log(
      'OAuth client registered; credentials saved to ignored gootip-front/.env.local.',
    );
  } catch (error) {
    const outcome = clientCreated
      ? 'The OAuth client was created, but local configuration did not finish; do not register another client.'
      : `Private OAuth client provisioning stopped during ${stage}; code=${safeErrorCode(error)}.`;
    console.error(outcome);
    process.exitCode = 1;
  } finally {
    adminPassword = '';
    if (auth && adminToken) {
      try {
        await auth.api.signOut({
          headers: new Headers({ authorization: `Bearer ${adminToken}` }),
        });
      } catch {
        console.error('Could not confirm admin-session revocation.');
      }
    }
    adminToken = '';
    await pool?.end();
    secretClient.destroy();
    readline.close();
  }
};

run().catch((error: unknown) => {
  console.error(
    `Private OAuth client provisioning failed; code=${safeErrorCode(error)}.`,
  );
  process.exitCode = 1;
});
