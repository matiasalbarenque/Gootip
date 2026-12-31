import { createHash, randomBytes, randomUUID } from 'node:crypto';
import { readFile, readdir } from 'node:fs/promises';

import {
  CreateQueueCommand,
  DeleteQueueCommand,
  ReceiveMessageCommand,
  SQSClient,
} from '@aws-sdk/client-sqs';
import { symmetricDecrypt } from 'better-auth/crypto';
import { afterAll, beforeAll, describe, expect, it } from 'vitest';

import {
  createAuth,
  createPostgresPool,
  type AppAuth,
} from '../src/auth/auth.js';
import {
  CMS_CALLBACK,
  CMS_ORIGIN,
  registerCmsOAuthClient,
} from '../src/auth/cms-oauth-client.js';
import type { CmsOtpEmailRequestedV1 } from '../src/auth/cms-otp-publisher.js';
import { readEnv } from '../src/config/env.js';
import { suiteDatabaseUrl } from './local-postgres.js';

const databaseUrl = suiteDatabaseUrl(
  'AUTH_CMS_OTP_TEST_DATABASE_URL',
  'gootip_test_cms_otp',
);
const issuer = 'http://localhost:3000';
const resource = 'urn:gootip:core:local';
const flociEndpoint = 'http://127.0.0.1:4566';

const browser = (auth: AppAuth | (() => AppAuth), ip: string) => {
  const cookies = new Map<string, string>();
  return async (path: string, body?: Record<string, string>) => {
    const headers = new Headers({
      accept: 'application/json',
      origin: CMS_ORIGIN,
      'x-gootip-client-ip': ip,
    });
    headers.set('cookie', Array.from(cookies.values()).join('; '));
    if (body) headers.set('content-type', 'application/json');
    const response = await (typeof auth === 'function' ? auth() : auth).handler(
      new Request(`${issuer}/api/auth${path}`, {
        headers,
        method: body ? 'POST' : 'GET',
        body: body && JSON.stringify(body),
      }),
    );
    for (const cookie of response.headers.getSetCookie()) {
      const pair = cookie.split(';', 1)[0] ?? '';
      const name = pair.slice(0, pair.indexOf('='));
      if (pair.endsWith('=')) cookies.delete(name);
      else cookies.set(name, pair);
    }
    return response;
  };
};

const beginOAuth = (clientId: string, scope: string, prompt?: string) => {
  const verifier = randomBytes(32).toString('base64url');
  const query = new URLSearchParams({
    client_id: clientId,
    redirect_uri: CMS_CALLBACK,
    resource,
    scope,
    state: randomUUID(),
    nonce: randomUUID(),
    response_type: 'code',
    code_challenge: createHash('sha256').update(verifier).digest('base64url'),
    code_challenge_method: 'S256',
  });
  if (prompt) query.set('prompt', prompt);
  return { verifier, path: `/oauth2/authorize?${query}` };
};

const oauthRedirect = async (response: Response) => {
  expect(response.status).toBe(200);
  return new URL((await response.json()).url);
};

const oauthToken = (
  auth: AppAuth,
  clientId: string,
  grant: Record<string, string>,
) =>
  auth.handler(
    new Request(`${issuer}/api/auth/oauth2/token`, {
      method: 'POST',
      body: new URLSearchParams({ resource, client_id: clientId, ...grant }),
    }),
  );

const exchangeOAuth = (
  auth: AppAuth,
  clientId: string,
  callback: URL,
  verifier: string,
) =>
  oauthToken(auth, clientId, {
    grant_type: 'authorization_code',
    redirect_uri: CMS_CALLBACK,
    code: callback.searchParams.get('code') ?? '',
    code_verifier: verifier,
  });

const accessClaims = (accessToken: string) =>
  JSON.parse(
    Buffer.from(accessToken.split('.')[1] ?? '', 'base64url').toString('utf8'),
  ) as { role?: string; gootip_email_otp?: string };

describe.skipIf(!databaseUrl)(
  'CMS email OTP against disposable PostgreSQL',
  () => {
    const envForDatabase = () => {
      const url = new URL(databaseUrl);
      return readEnv({
        POSTGRES_DB_HOST: url.hostname,
        POSTGRES_DB_PORT: url.port,
        POSTGRES_DB_NAME: url.pathname.slice(1),
        POSTGRES_DB_USER: url.username,
        POSTGRES_DB_PASSWORD: decodeURIComponent(url.password),
        BETTER_AUTH_URL: issuer,
        BETTER_AUTH_SECRET: randomBytes(48).toString('base64url'),
        JWT_AUDIENCE: resource,
        AUTH_OAUTH_RESOURCE: resource,
        FRONTEND_URL: 'http://localhost:3001',
        ADDITIONAL_FRONTEND_URLS: CMS_ORIGIN,
      });
    };
    let env: ReturnType<typeof envForDatabase>;
    let pool: ReturnType<typeof createPostgresPool>;
    let provisioningAuth: AppAuth;
    let clientId: string;
    let alternateClientId: string;

    const createFixture = async (
      role: 'admin' | 'editor' | 'user',
      emailVerified = true,
    ) => {
      const email = `${role}-${randomUUID()}@example.com`;
      const password = randomBytes(24).toString('base64url');
      const { user } = await provisioningAuth.api.createUser({
        body: { email, password, name: role, role },
      });
      await pool.query(
        'update auth."user" set "twoFactorEnabled" = $1, "emailVerified" = $2 where id = $3',
        [role !== 'user', emailVerified, user.id],
      );
      return { id: user.id, email, password };
    };

    const readMailbox = async (auth: AppAuth, jobId: string) => {
      const result = await pool.query<{ encryptedCode: string }>(
        'select "encryptedCode" from auth."emailOtpDelivery" where "jobId" = $1 and state = $2',
        [jobId, 'published'],
      );
      const delivery = result.rows[0];
      if (!delivery) throw new Error('The test mailbox has no published job.');
      return symmetricDecrypt({
        key: (await auth.$context).secretConfig,
        data: delivery.encryptedCode,
      });
    };

    beforeAll(async () => {
      env = envForDatabase();
      pool = createPostgresPool(env);
      const directory = new URL('../migrations/', import.meta.url);
      await pool.query('create schema auth');
      for (const file of (await readdir(directory))
        .filter((name) => name.endsWith('.sql'))
        .sort()) {
        await pool.query(await readFile(new URL(file, directory), 'utf8'));
      }
      provisioningAuth = createAuth(env, pool);
      const fixture = await createFixture('admin');
      const session = await provisioningAuth.api.signInEmail({
        body: { email: fixture.email, password: fixture.password },
      });
      const client = await registerCmsOAuthClient(
        provisioningAuth,
        env,
        new Headers({ authorization: `Bearer ${session.token}` }),
      );
      clientId = client.client_id;
      alternateClientId = (
        await registerCmsOAuthClient(
          provisioningAuth,
          env,
          new Headers({ authorization: `Bearer ${session.token}` }),
          true,
        )
      ).client_id;
    });

    afterAll(async () => {
      await pool?.end();
    });

    it('retries publication with one job ID and verifies the original OAuth request once', async () => {
      const jobs: CmsOtpEmailRequestedV1[] = [];
      const auth = createAuth(env, pool, undefined, async (job) => {
        jobs.push(job);
        if (jobs.length === 1) throw new Error('Synthetic publish failure');
      });
      const fixture = await createFixture('admin');
      const request = browser(auth, '192.0.2.10');
      const verifier = randomBytes(32).toString('base64url');
      const state = randomUUID();
      const query = new URLSearchParams({
        client_id: clientId,
        redirect_uri: CMS_CALLBACK,
        resource,
        state,
        response_type: 'code',
        scope: 'openid profile',
        nonce: randomUUID(),
        code_challenge: createHash('sha256')
          .update(verifier)
          .digest('base64url'),
        code_challenge_method: 'S256',
      });
      const start = await request(`/oauth2/authorize?${query}`);
      const oauthQuery = new URL((await start.json()).url).search.slice(1);
      const credentials = { email: fixture.email, password: fixture.password };
      expect(
        (
          await request('/sign-in/email', {
            ...credentials,
            oauth_query: oauthQuery,
          })
        ).status,
      ).toBe(200);
      const failed = await request('/two-factor/send-otp', {});
      expect(failed.status).toBe(503);
      expect((await failed.json()).code).toBe('CMS_OTP_DELIVERY_RETRY');
      expect(await (await request('/get-session')).json()).toBeNull();

      const sent = await request('/two-factor/send-otp', {});
      expect(sent.status).toBe(200);
      expect(await sent.json()).toEqual({
        status: true,
        destination: 'a***@example.com',
      });
      expect(jobs[1]).toEqual(jobs[0]);
      expect((await request('/two-factor/send-otp', {})).status).toBe(429);
      const code = await readMailbox(auth, jobs[0]!.jobId);
      const verifications = await Promise.all([
        request('/two-factor/verify-otp', { code, oauth_query: oauthQuery }),
        request('/two-factor/verify-otp', { code, oauth_query: oauthQuery }),
      ]);
      expect(verifications.map(({ status }) => status).sort()).toEqual([
        200, 401,
      ]);
      const callback = new URL(
        (await verifications.find(({ status }) => status === 200)!.json()).url,
      );
      expect(callback.origin + callback.pathname).toBe(CMS_CALLBACK);
      expect(callback.searchParams.get('state')).toBe(state);
      expect(callback.searchParams.get('iss')).toBe(issuer);
      const token = await auth.handler(
        new Request(`${issuer}/api/auth/oauth2/token`, {
          method: 'POST',
          body: new URLSearchParams({
            grant_type: 'authorization_code',
            resource,
            client_id: clientId,
            redirect_uri: CMS_CALLBACK,
            code: callback.searchParams.get('code') ?? '',
            code_verifier: verifier,
          }),
        }),
      );
      expect(token.status).toBe(200);
      expect(
        (
          await pool.query(
            'select 1 from auth."emailOtpDelivery" where "jobId" = $1',
            [jobs[0]!.jobId],
          )
        ).rowCount,
      ).toBe(0);
    });

    it('limits sends and preserves the failure budget on resend across Auth instances', async () => {
      const jobs: CmsOtpEmailRequestedV1[] = [];
      const capture = async (job: CmsOtpEmailRequestedV1) => {
        jobs.push(job);
      };
      const first = createAuth(env, pool, undefined, capture);
      const second = createAuth(env, pool, undefined, capture);
      const fixture = await createFixture('editor');
      const credentials = { email: fixture.email, password: fixture.password };
      const request = browser(first, '192.0.2.11');
      const other = browser(second, '192.0.2.12');
      expect((await request('/sign-in/email', credentials)).status).toBe(200);
      expect((await other('/sign-in/email', credentials)).status).toBe(200);
      const sends = await Promise.all([
        request('/two-factor/send-otp', {}),
        other('/two-factor/send-otp', {}),
      ]);
      expect(sends.map(({ status }) => status).sort()).toEqual([200, 429]);
      const active = sends[0]?.ok ? request : other;
      const incorrectCode = async () =>
        (await readMailbox(first, jobs.at(-1)!.jobId)) === '000000'
          ? '000001'
          : '000000';
      for (let failure = 0; failure < 4; failure += 1) {
        const response = await active('/two-factor/verify-otp', {
          code: await incorrectCode(),
        });
        expect(response.status).toBe(401);
      }
      const advanceCooldown = () =>
        pool.query(
          'update auth."emailOtpSend" set "createdAt" = "createdAt" - interval \'61 seconds\' where "userId" = $1',
          [fixture.id],
        );
      await advanceCooldown();
      expect((await active('/two-factor/send-otp', {})).status).toBe(200);
      expect(
        (
          await pool.query(
            'select 1 from auth."emailOtpDelivery" where "jobId" = $1',
            [jobs[0]!.jobId],
          )
        ).rowCount,
      ).toBe(0);
      const exhausted = await active('/two-factor/verify-otp', {
        code: await incorrectCode(),
      });
      expect(exhausted.status).toBe(429);
      expect((await exhausted.json()).code).toBe('CMS_OTP_ATTEMPTS_EXHAUSTED');
      expect((await active('/two-factor/send-otp', {})).status).toBe(401);

      const fresh = browser(first, '192.0.2.13');
      expect((await fresh('/sign-in/email', credentials)).status).toBe(200);
      await advanceCooldown();
      expect((await fresh('/two-factor/send-otp', {})).status).toBe(200);
      await advanceCooldown();
      expect((await fresh('/two-factor/send-otp', {})).status).toBe(429);
      expect(jobs).toHaveLength(3);
    });

    it('publishes no job for wrong credentials or an unverified recipient', async () => {
      const jobs: CmsOtpEmailRequestedV1[] = [];
      const auth = createAuth(env, pool, undefined, async (job) => {
        jobs.push(job);
      });
      const request = browser(auth, '192.0.2.14');
      const fixture = await createFixture('editor', false);
      expect(
        (
          await request('/sign-in/email', {
            email: fixture.email,
            password: 'wrong-fixture-password',
          })
        ).status,
      ).toBe(401);
      expect((await request('/two-factor/send-otp', {})).status).toBe(401);
      expect(
        (
          await request('/sign-in/email', {
            email: fixture.email,
            password: fixture.password,
          })
        ).status,
      ).toBe(200);
      expect((await request('/two-factor/send-otp', {})).status).toBe(403);
      expect(jobs).toHaveLength(0);
    });

    it('expires a pending challenge and shares OTP route IP limits', async () => {
      const auth = createAuth(env, pool, undefined, async () => {});
      const request = browser(auth, '192.0.2.20');
      const fixture = await createFixture('editor');
      expect(
        (
          await request('/sign-in/email', {
            email: fixture.email,
            password: fixture.password,
          })
        ).status,
      ).toBe(200);
      await pool.query(
        'update auth.verification set "expiresAt" = now() where value = $1 and identifier like \'2fa-%\'',
        [fixture.id],
      );
      const second = createAuth(env, pool, undefined, async () => {});
      const other = browser(second, '192.0.2.20');
      const statuses = await Promise.all(
        Array.from({ length: 12 }, async (_, index) => {
          const client = index % 2 === 0 ? request : other;
          return (await client('/two-factor/send-otp', {})).status;
        }),
      );
      expect(statuses.filter((status) => status === 401)).toHaveLength(10);
      expect(statuses.filter((status) => status === 429)).toHaveLength(2);
      expect(
        (await request('/two-factor/verify-otp', { code: '000000' })).status,
      ).toBe(401);
    });

    it('requires fresh verification after promotion and covers alternate OAuth clients and refresh', async () => {
      const jobs: CmsOtpEmailRequestedV1[] = [];
      const enforced = createAuth(
        { ...env, AUTH_CMS_OTP_REQUIRED: 'true' },
        pool,
        undefined,
        async (job) => {
          jobs.push(job);
        },
      );
      const fixture = await createFixture('user');
      const credentials = { email: fixture.email, password: fixture.password };
      let active = provisioningAuth;
      const request = browser(() => active, '192.0.2.30');
      const initial = await request('/sign-in/email', credentials);
      expect(initial.status).toBe(200);
      const { token: oldSession } = await initial.json();
      const scope = 'openid profile offline_access';
      const oldGrant = beginOAuth(alternateClientId, scope);
      const oldCallback = await oauthRedirect(await request(oldGrant.path));
      const oldTokens = await exchangeOAuth(
        provisioningAuth,
        alternateClientId,
        oldCallback,
        oldGrant.verifier,
      );
      expect(oldTokens.status).toBe(200);
      const { refresh_token: oldRefresh } = await oldTokens.json();
      const pendingGrant = beginOAuth(alternateClientId, scope);
      const pendingCallback = await oauthRedirect(
        await request(pendingGrant.path),
      );

      await pool.query('update auth."user" set role = $1 where id = $2', [
        'admin',
        fixture.id,
      ]);
      active = enforced;
      const access = await oauthRedirect(
        await request(beginOAuth(alternateClientId, scope, 'none').path),
      );
      expect(access.searchParams.get('error')).toBe('interaction_required');
      expect(
        (
          await exchangeOAuth(
            enforced,
            alternateClientId,
            pendingCallback,
            pendingGrant.verifier,
          )
        ).status,
      ).toBe(400);
      expect(
        (
          await oauthToken(enforced, alternateClientId, {
            grant_type: 'refresh_token',
            refresh_token: oldRefresh,
          })
        ).status,
      ).toBe(400);
      const adminAccess = await enforced.handler(
        new Request(`${issuer}/api/auth/admin/list-users`, {
          headers: {
            authorization: `Bearer ${oldSession}`,
            origin: CMS_ORIGIN,
          },
        }),
      );
      expect(adminAccess.status).toBe(403);
      expect((await request('/get-session')).status).toBe(403);

      const grant = beginOAuth(alternateClientId, scope);
      const login = await oauthRedirect(await request(grant.path));
      const oauthQuery = login.search.slice(1);
      const pending = await request('/sign-in/email', {
        ...credentials,
        oauth_query: oauthQuery,
      });
      expect(pending.status).toBe(200);
      expect(await pending.json()).toEqual({
        twoFactorRedirect: true,
        twoFactorMethods: ['otp'],
      });
      expect(await (await request('/get-session')).json()).toBeNull();
      expect((await request('/two-factor/send-otp', {})).status).toBe(200);
      const code = await readMailbox(enforced, jobs[0]!.jobId);
      const callback = await oauthRedirect(
        await request('/two-factor/verify-otp', {
          code,
          oauth_query: oauthQuery,
        }),
      );
      const issued = await exchangeOAuth(
        enforced,
        alternateClientId,
        callback,
        grant.verifier,
      );
      expect(issued.status).toBe(200);
      const { access_token: accessToken, refresh_token: refreshToken } =
        await issued.json();
      expect(accessClaims(accessToken)).toMatchObject({
        role: 'admin',
        gootip_email_otp: 'email_otp',
      });
      expect((await request('/get-session')).status).toBe(200);
      expect((await request('/admin/list-users')).status).toBe(200);

      const silent = beginOAuth(clientId, 'openid profile', 'none');
      const silentCallback = await oauthRedirect(await request(silent.path));
      const renewed = await exchangeOAuth(
        enforced,
        clientId,
        silentCallback,
        silent.verifier,
      );
      expect(renewed.status).toBe(200);
      expect(accessClaims((await renewed.json()).access_token)).toMatchObject({
        role: 'admin',
        gootip_email_otp: 'email_otp',
      });
      const refreshed = await oauthToken(enforced, alternateClientId, {
        grant_type: 'refresh_token',
        refresh_token: refreshToken,
      });
      expect(refreshed.status).toBe(200);
      const refreshedTokens = await refreshed.json();
      expect(accessClaims(refreshedTokens.access_token)).toMatchObject({
        role: 'admin',
        gootip_email_otp: 'email_otp',
      });

      expect((await request('/sign-out', {})).status).toBe(200);
      expect(
        (
          await oauthToken(enforced, alternateClientId, {
            grant_type: 'refresh_token',
            refresh_token: refreshedTokens.refresh_token,
          })
        ).status,
      ).toBe(400);
      const afterSignOut = await oauthRedirect(
        await request(beginOAuth(clientId, 'openid profile', 'none').path),
      );
      expect(afterSignOut.searchParams.get('error')).toBe('login_required');
    });

    it('challenges new verified staff while keeping ordinary storefront sign-in unchanged', async () => {
      const enforced = createAuth(
        { ...env, AUTH_CMS_OTP_REQUIRED: 'true' },
        pool,
        undefined,
        async () => {},
      );
      const staff = await createFixture('editor');
      await pool.query(
        'update auth."user" set "twoFactorEnabled" = false where id = $1',
        [staff.id],
      );
      const request = browser(enforced, '192.0.2.31');
      const pending = await request('/sign-in/email', {
        email: staff.email,
        password: staff.password,
      });
      expect((await pending.json()).twoFactorRedirect).toBe(true);

      const unverified = await createFixture('editor', false);
      expect(
        (
          await request('/sign-in/email', {
            email: unverified.email,
            password: unverified.password,
          })
        ).status,
      ).toBe(403);

      const customer = await createFixture('user', false);
      const storefront = browser(enforced, '192.0.2.32');
      const signIn = await storefront('/sign-in/email', {
        email: customer.email,
        password: customer.password,
      });
      expect(signIn.status).toBe(200);
      expect((await signIn.json()).twoFactorRedirect).toBeUndefined();
      const grant = beginOAuth(alternateClientId, 'openid profile');
      const callback = await oauthRedirect(await storefront(grant.path));
      const tokens = await exchangeOAuth(
        enforced,
        alternateClientId,
        callback,
        grant.verifier,
      );
      expect(tokens.status).toBe(200);
      expect(accessClaims((await tokens.json()).access_token)).toMatchObject({
        role: 'user',
      });
    });

    it('requires a live verified session on the legacy JWT path', async () => {
      const legacyEnv = { ...env, AUTH_OAUTH_RESOURCE: undefined };
      const jobs: CmsOtpEmailRequestedV1[] = [];
      const legacy = createAuth(legacyEnv, pool);
      const enforced = createAuth(
        { ...legacyEnv, AUTH_CMS_OTP_REQUIRED: 'true' },
        pool,
        undefined,
        async (job) => {
          jobs.push(job);
        },
      );
      const fixture = await createFixture('editor');
      const credentials = { email: fixture.email, password: fixture.password };
      let active = legacy;
      const request = browser(() => active, '192.0.2.33');
      expect((await request('/sign-in/email', credentials)).status).toBe(200);
      expect((await request('/token')).status).toBe(200);
      active = enforced;
      expect((await request('/token')).status).toBe(403);

      expect((await request('/sign-in/email', credentials)).status).toBe(200);
      expect((await request('/two-factor/send-otp', {})).status).toBe(200);
      const code = await readMailbox(enforced, jobs[0]!.jobId);
      expect((await request('/two-factor/verify-otp', { code })).status).toBe(
        200,
      );
      const token = await request('/token');
      expect(token.status).toBe(200);
      expect(accessClaims((await token.json()).token)).toMatchObject({
        role: 'editor',
        gootip_email_otp: 'email_otp',
      });

      await pool.query(
        'update auth.session set "expiresAt" = now() where "userId" = $1',
        [fixture.id],
      );
      expect((await request('/token')).status).toBe(401);
    });

    it.skipIf(process.env.AUTH_CMS_OTP_TEST_FLOCI !== 'true')(
      'publishes only the opaque contract to a Floci standard queue',
      async () => {
        const sqs = new SQSClient({
          endpoint: flociEndpoint,
          region: 'us-east-2',
          credentials: { accessKeyId: 'test', secretAccessKey: 'test' },
          useQueueUrlAsEndpoint: false,
        });
        const { QueueUrl: queueUrl } = await sqs.send(
          new CreateQueueCommand({ QueueName: `cms-otp-${randomUUID()}` }),
        );
        if (!queueUrl)
          throw new Error('Floci did not return the test queue URL.');
        try {
          const auth = createAuth(
            {
              ...env,
              AUTH_CMS_OTP_QUEUE_URL: queueUrl,
              AUTH_CMS_OTP_SQS_ENDPOINT: flociEndpoint,
            },
            pool,
          );
          const request = browser(auth, '192.0.2.15');
          const fixture = await createFixture('editor');
          expect(
            (
              await request('/sign-in/email', {
                email: fixture.email,
                password: fixture.password,
              })
            ).status,
          ).toBe(200);
          expect((await request('/two-factor/send-otp', {})).status).toBe(200);
          const { Messages } = await sqs.send(
            new ReceiveMessageCommand({
              QueueUrl: queueUrl,
              WaitTimeSeconds: 1,
            }),
          );
          expect(Messages).toHaveLength(1);
          const job = JSON.parse(
            Messages?.[0]?.Body ?? '{}',
          ) as CmsOtpEmailRequestedV1;
          expect(job).toEqual({
            version: 1,
            type: 'cms-otp-email-requested',
            jobId: expect.any(String),
          });
          const code = await readMailbox(auth, job.jobId);
          expect(
            (await request('/two-factor/verify-otp', { code })).status,
          ).toBe(200);
        } finally {
          await sqs.send(new DeleteQueueCommand({ QueueUrl: queueUrl }));
          sqs.destroy();
        }
      },
    );
  },
);
