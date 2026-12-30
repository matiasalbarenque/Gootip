import { tryGetCurrentAuthEndpointContext } from '@better-auth/core/context';
import type { OAuthProviderExtension } from '@better-auth/oauth-provider';
import {
  APIError,
  createAuthMiddleware,
  dispatchAuthEndpoint,
  getSession,
} from 'better-auth/api';
import { deleteSessionCookie, expireCookie } from 'better-auth/cookies';

type StaffRole = 'admin' | 'editor';

export const staffRole = (value: unknown): StaffRole | undefined => {
  const roles =
    typeof value === 'string'
      ? value.split(',').map((role) => role.trim())
      : [];
  if (roles.includes('admin')) return 'admin';
  if (roles.includes('editor')) return 'editor';
  return undefined;
};

type PolicySession = Record<string, unknown>;
type PolicyUser = { role?: unknown; emailVerified?: unknown };

export const hasStaffOtp = (user: PolicyUser, session?: PolicySession) =>
  user.emailVerified === true && session?.emailOtpVerified === true;

const staffOtpRequired = () =>
  new APIError('FORBIDDEN', { code: 'CMS_OTP_REQUIRED' });

export const staffSessionFields = {
  emailOtpVerified: {
    type: 'boolean' as const,
    input: false,
    required: true,
    defaultValue: false,
  },
};

export const staffSignInPreparation = () => ({
  id: 'staff-otp-sign-in',
  hooks: {
    after: [
      {
        matcher: ({ path }: { path?: string }) => path === '/sign-in/email',
        handler: createAuthMiddleware(async (ctx) => {
          const pending = ctx.context.newSession;
          if (!pending) return;

          const staff = Boolean(staffRole(pending.user.role));
          if (staff && pending.user.emailVerified !== true) {
            deleteSessionCookie(ctx);
            await ctx.context.internalAdapter.deleteSession(
              pending.session.token,
            );
            ctx.context.setNewSession(null);
            throw new APIError('FORBIDDEN', {
              code: 'CMS_OTP_VERIFIED_EMAIL_REQUIRED',
            });
          }

          if (Boolean(pending.user.twoFactorEnabled) !== staff) {
            const user = await ctx.context.internalAdapter.updateUser(
              pending.user.id,
              { twoFactorEnabled: staff },
            );
            ctx.context.setNewSession({ ...pending, user });
          }
        }),
      },
    ],
  },
});

export const staffSessionPolicy = () => ({
  id: 'staff-otp-session',
  hooks: {
    before: [
      {
        matcher: ({ path }: { path?: string }) =>
          Boolean(
            path?.startsWith('/admin/') ||
            path === '/oauth2/consent' ||
            path === '/oauth2/continue',
          ),
        handler: createAuthMiddleware(async (ctx) => {
          const headers = new Headers(ctx.headers ?? ctx.request?.headers);
          if (!headers.has('cookie') && !headers.has('authorization')) return;

          // The SDK dispatch resolves both browser cookies and Better Auth bearer sessions.
          await dispatchAuthEndpoint(getSession(), {
            context: ctx.context,
            headers,
            method: 'GET',
            query: { disableCookieCache: true, disableRefresh: true },
            asResponse: false,
          });
        }),
      },
    ],
    after: [
      {
        matcher: ({ path }: { path?: string }) =>
          path === '/sign-in/email' || path === '/get-session',
        handler: createAuthMiddleware(async (ctx) => {
          const current =
            ctx.path === '/get-session'
              ? ctx.context.session
              : ctx.context.newSession;
          if (
            !current ||
            !staffRole(current.user.role) ||
            hasStaffOtp(current.user, current.session)
          )
            return;

          if (ctx.path === '/get-session') {
            ctx.context.session = null;
            ctx.context.setNewSession(null);
            deleteSessionCookie(ctx);
            throw staffOtpRequired();
          }

          // A credential response must leave staff pending even if a trusted-device cookie exists.
          deleteSessionCookie(ctx);
          expireCookie(ctx, ctx.context.createAuthCookie('trust_device'));
          await ctx.context.internalAdapter.deleteSession(
            current.session.token,
          );
          ctx.context.setNewSession(null);
          throw staffOtpRequired();
        }),
      },
    ],
  },
});

export const legacyStaffClaims = (user: PolicyUser, session: PolicySession) => {
  const role = staffRole(user.role);
  if (!role) return { role: 'user' };
  if (!hasStaffOtp(user, session)) throw staffOtpRequired();
  return { role, gootip_email_otp: 'email_otp' };
};

const invalidStaffGrant = () =>
  new APIError('BAD_REQUEST', {
    error: 'invalid_grant',
    error_description: 'Staff email verification is required.',
  });

export const requireStaffResource = (
  user: PolicyUser | null | undefined,
  originalResource: string | string[] | undefined,
) => {
  if (!staffRole(user?.role)) return;
  // The provider invokes the session-aware access-token extension only for JWTs.
  const resource: unknown =
    tryGetCurrentAuthEndpointContext()?.body?.resource ?? originalResource;
  if (
    !(typeof resource === 'string' && resource.length > 0) &&
    !(Array.isArray(resource) && resource.length > 0)
  ) {
    throw new APIError('BAD_REQUEST', {
      error: 'invalid_target',
      error_description: 'Staff tokens require a resource indicator.',
    });
  }
};

export const staffOAuthClaims: OAuthProviderExtension = {
  claims: {
    accessToken: async ({ ctx, user, sessionId, grantType }) => {
      if (!user || !staffRole(user.role) || !grantType) return {};
      if (!sessionId) throw invalidStaffGrant();

      const session = await ctx.context.adapter.findOne<PolicySession>({
        model: 'session',
        where: [
          { field: 'id', value: sessionId },
          { field: 'userId', value: user.id },
          { field: 'expiresAt', operator: 'gt', value: new Date() },
        ],
      });
      if (!session || !hasStaffOtp(user, session)) throw invalidStaffGrant();
      return { gootip_email_otp: 'email_otp' };
    },
  },
};
