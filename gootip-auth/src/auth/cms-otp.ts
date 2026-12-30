import { AsyncLocalStorage } from 'node:async_hooks';
import { randomUUID } from 'node:crypto';

import type { GenericEndpointContext } from '@better-auth/core';
import { runWithTransaction } from '@better-auth/core/context';
import {
  APIError,
  createAuthEndpoint,
  getAuthoritativeSessionFromCtx,
  isAPIError,
} from 'better-auth/api';
import { expireCookie } from 'better-auth/cookies';
import { symmetricEncrypt } from 'better-auth/crypto';
import { getAdapter } from 'better-auth/db/adapter';
import { twoFactor } from 'better-auth/plugins';
import { type Kysely, sql, type Transaction } from 'kysely';

import type { CmsOtpPublisher } from './cms-otp-publisher.js';
import { staffRole } from './staff-otp-policy.js';

const MAX_FAILURES = 5;
const CHALLENGE_COOKIE = 'two_factor';

const cmsOtpOptions = {
  twoFactorCookieMaxAge: 600,
  totpOptions: { disable: true },
  otpOptions: {
    digits: 6,
    period: 5,
    storeOTP: 'encrypted' as const,
    allowedAttempts: MAX_FAILURES,
  },
};

export const cmsOtpSchemaPlugin = () => twoFactor(cmsOtpOptions);

interface Challenge {
  id: string;
  identifier: string;
  userId: string;
  expiresAt: Date;
}

interface Delivery {
  jobId: string;
  recipient: string;
  state: 'pending' | 'published';
}

const expired = () =>
  new APIError('UNAUTHORIZED', { code: 'CMS_OTP_CHALLENGE_EXPIRED' });
const locked = () =>
  new APIError('TOO_MANY_REQUESTS', { code: 'CMS_OTP_ATTEMPTS_EXHAUSTED' });

const maskDestination = (email: string) => {
  const at = email.lastIndexOf('@');
  return `${email.slice(0, 1)}***${email.slice(at)}`;
};

const getChallenge = async (db: Transaction<unknown>, identifier: string) => {
  const result = await sql<Challenge>`
    select id, identifier, value as "userId", "expiresAt"
    from auth.verification
    where identifier = ${identifier} and "expiresAt" > clock_timestamp()
    for update
  `.execute(db);
  const challenge = result.rows[0];
  if (!challenge) throw expired();
  return challenge;
};

const getEligibleAccount = async (db: Transaction<unknown>, userId: string) => {
  const result = await sql<{ email: string; role: string }>`
    select email, role from auth."user"
    where id = ${userId} and "emailVerified" and "twoFactorEnabled"
    for no key update
  `.execute(db);
  const account = result.rows[0];
  if (!account || !staffRole(account.role)) {
    throw new APIError('FORBIDDEN', {
      code: 'CMS_OTP_VERIFIED_EMAIL_REQUIRED',
    });
  }
  return account;
};

const getDelivery = async (db: Transaction<unknown>, challenge: Challenge) => {
  const result = await sql<Delivery>`
    select "jobId", recipient, state from auth."emailOtpDelivery"
    where "challengeId" = ${challenge.id} and "expiresAt" > clock_timestamp()
  `.execute(db);
  return result.rows[0];
};

const enforceSendBudget = async (db: Transaction<unknown>, userId: string) => {
  const result = await sql<{ retryAfter: number }>`
    select greatest(
      coalesce(ceil(extract(epoch from max("createdAt") + interval '60 seconds' - clock_timestamp())), 0),
      case when count(*) >= 3
        then ceil(extract(epoch from min("createdAt") + interval '15 minutes' - clock_timestamp()))
        else 0 end
    )::int as "retryAfter"
    from auth."emailOtpSend"
    where "userId" = ${userId} and "createdAt" > clock_timestamp() - interval '15 minutes'
  `.execute(db);
  const retryAfter = result.rows[0]?.retryAfter ?? 0;
  if (retryAfter > 0) {
    throw new APIError('TOO_MANY_REQUESTS', {
      code: 'CMS_OTP_SEND_LIMIT',
      retryAfter,
    });
  }
};

const withPendingChallenge = async <Result>(
  db: Kysely<unknown>,
  ctx: GenericEndpointContext,
  operation: (
    tx: Transaction<unknown>,
    challenge: Challenge,
    email: string,
  ) => Promise<Result>,
) => {
  const cookie = ctx.context.createAuthCookie(CHALLENGE_COOKIE);
  const identifier = await ctx.getSignedCookie(cookie.name, ctx.context.secret);
  if (!identifier || (await getAuthoritativeSessionFromCtx(ctx)))
    throw expired();

  return db.transaction().execute(async (tx) => {
    const challenge = await getChallenge(tx, identifier);
    const { email } = await getEligibleAccount(tx, challenge.userId);
    const adapter = await getAdapter({
      ...ctx.context.options,
      // The main adapter checks the schema. A Kysely transaction cannot acquire
      // another connection for the adapter's schema introspection.
      advanced: {
        ...ctx.context.options.advanced,
        database: {
          ...ctx.context.options.advanced?.database,
          validateSchema: false,
        },
      },
      database: {
        db: tx,
        type: 'postgres',
        schemaName: 'auth',
        transaction: false,
      },
    });
    // Both direct adapter reads and internal verification/session writes use
    // this transaction's connection while the challenge row is locked.
    const originalAdapter = ctx.context.adapter;
    ctx.context.adapter = adapter;
    try {
      return await runWithTransaction(adapter, () =>
        operation(tx, challenge, email),
      );
    } finally {
      ctx.context.adapter = originalAdapter;
    }
  });
};

export const createCmsOtpPlugin = (
  db: Kysely<unknown>,
  publish: CmsOtpPublisher,
) => {
  const capture = new AsyncLocalStorage<{ code?: string }>();
  const native = twoFactor({
    ...cmsOtpOptions,
    otpOptions: {
      ...cmsOtpOptions.otpOptions,
      sendOTP: ({ otp }) => {
        const attempt = capture.getStore();
        if (attempt) attempt.code = otp;
      },
    },
  });
  const sendOtp = native.endpoints.sendTwoFactorOTP;
  const verifyOtp = native.endpoints.verifyTwoFactorOTP;

  return {
    ...native,
    // Staff enrollment is managed by Auth. Expose no trusted-device, backup-code,
    // or self-service factor enrollment operations in the CMS email flow.
    endpoints: {
      sendTwoFactorOTP: createAuthEndpoint(
        sendOtp.path,
        {
          ...sendOtp.options,
          metadata: { ...sendOtp.options.metadata, noStore: true },
        },
        async (ctx) => {
          const delivery = await withPendingChallenge(
            db,
            ctx,
            async (tx, challenge, email) => {
              const pending = await getDelivery(tx, challenge);
              if (pending?.state === 'pending' && pending.recipient === email)
                return pending;
              await enforceSendBudget(tx, challenge.userId);

              await sql`delete from auth."emailOtpSend" where "createdAt" <= clock_timestamp() - interval '15 minutes'`.execute(
                tx,
              );
              await sql`delete from auth."emailOtpDelivery" where "expiresAt" <= clock_timestamp() or "challengeId" = ${challenge.id}`.execute(
                tx,
              );
              await ctx.context.internalAdapter.deleteVerificationByIdentifier(
                `2fa-otp-${challenge.identifier}`,
              );

              const attempt: { code?: string } = {};
              await capture.run(attempt, () =>
                sendOtp({ ...ctx, body: {}, asResponse: false }),
              );
              if (!attempt.code)
                throw new APIError('INTERNAL_SERVER_ERROR', {
                  code: 'CMS_OTP_UNAVAILABLE',
                });

              const jobId = randomUUID();
              const encryptedCode = await symmetricEncrypt({
                key: ctx.context.secretConfig,
                data: attempt.code,
              });
              await sql`
            insert into auth."emailOtpDelivery" ("jobId", "challengeId", recipient, "encryptedCode", "expiresAt", state)
            values (${jobId}, ${challenge.id}, ${email}, ${encryptedCode},
              least(${challenge.expiresAt}::timestamptz, clock_timestamp() + interval '5 minutes'), 'pending')
          `.execute(tx);
              await sql`
            insert into auth."emailOtpSend" (id, "userId") values (${jobId}, ${challenge.userId})
          `.execute(tx);
              return { jobId, recipient: email };
            },
          );

          const publishAttemptId = randomUUID();
          const claimed = await sql`
          update auth."emailOtpDelivery"
          set "publishAttemptId" = ${publishAttemptId}, "publishAttemptUntil" = clock_timestamp() + interval '10 seconds'
          where "jobId" = ${delivery.jobId} and state = 'pending' and "expiresAt" > clock_timestamp()
            and ("publishAttemptUntil" is null or "publishAttemptUntil" <= clock_timestamp())
        `.execute(db);
          if (claimed.numAffectedRows === 0n) {
            throw new APIError('TOO_MANY_REQUESTS', {
              code: 'CMS_OTP_SEND_IN_PROGRESS',
            });
          }

          const publishDelivery = async () => {
            await publish({
              version: 1,
              type: 'cms-otp-email-requested',
              jobId: delivery.jobId,
            });
            return sql`
              update auth."emailOtpDelivery"
              set state = 'published', "publishAttemptId" = null, "publishAttemptUntil" = null
              where "jobId" = ${delivery.jobId} and "publishAttemptId" = ${publishAttemptId}
                and "expiresAt" > clock_timestamp()
            `.execute(db);
          };
          const updated = await publishDelivery().catch(async () => {
            ctx.context.logger.warn('CMS email OTP publication failed');
            await sql`
              update auth."emailOtpDelivery" set "publishAttemptId" = null, "publishAttemptUntil" = null
              where "jobId" = ${delivery.jobId} and "publishAttemptId" = ${publishAttemptId}
            `
              .execute(db)
              .catch(() => undefined);
            throw new APIError('SERVICE_UNAVAILABLE', {
              code: 'CMS_OTP_DELIVERY_RETRY',
            });
          });
          if (updated.numAffectedRows === 0n) throw expired();

          return ctx.json({
            status: true,
            destination: maskDestination(delivery.recipient),
          });
        },
      ),
      verifyTwoFactorOTP: createAuthEndpoint(
        verifyOtp.path,
        {
          ...verifyOtp.options,
          metadata: { ...verifyOtp.options.metadata, noStore: true },
        },
        async (ctx) => {
          const result = await withPendingChallenge(
            db,
            ctx,
            async (tx, challenge, email) => {
              const delivery = await getDelivery(tx, challenge);
              if (
                delivery?.state !== 'published' ||
                delivery.recipient !== email
              ) {
                throw new APIError('BAD_REQUEST', {
                  code: 'CMS_OTP_SEND_REQUIRED',
                });
              }

              try {
                const verified = await verifyOtp({
                  ...ctx,
                  body: { code: ctx.body.code, trustDevice: false },
                  asResponse: false,
                  returnHeaders: true,
                  returnStatus: false,
                });
                const session = ctx.context.newSession?.session;
                if (!session || session.userId !== challenge.userId) {
                  throw new APIError('INTERNAL_SERVER_ERROR', {
                    code: 'CMS_OTP_UNAVAILABLE',
                  });
                }
                await sql`
                  update auth.session set "emailOtpVerified" = true
                  where id = ${session.id} and "userId" = ${challenge.userId}
                `.execute(tx);
                session.emailOtpVerified = true;
                await ctx.context.internalAdapter.deleteVerificationByIdentifier(
                  `2fa-attempts-${challenge.identifier}`,
                );
                return { verified };
              } catch (error) {
                if (!isAPIError(error) || error.body?.code !== 'INVALID_CODE')
                  throw error;

                const attempts = `2fa-attempts-${challenge.identifier}`;
                const updated = await sql<{ failures: number }>`
              update auth.verification set value = (value::int + 1)::text
              where identifier = ${attempts}
              returning value::int as failures
            `.execute(tx);
                if ((updated.rows[0]?.failures ?? MAX_FAILURES) < MAX_FAILURES)
                  return { error };

                await ctx.context.internalAdapter.deleteVerificationByIdentifier(
                  attempts,
                );
                await ctx.context.internalAdapter.deleteVerificationByIdentifier(
                  `2fa-otp-${challenge.identifier}`,
                );
                await ctx.context.internalAdapter.deleteVerificationByIdentifier(
                  challenge.identifier,
                );
                expireCookie(
                  ctx,
                  ctx.context.createAuthCookie(CHALLENGE_COOKIE),
                );
                return { error: locked() };
              }
            },
          );

          if ('error' in result) throw result.error;
          result.verified.headers?.forEach((value, name) =>
            ctx.responseHeaders.append(name, value),
          );
          return ctx.json(result.verified.response);
        },
      ),
    },
  };
};
