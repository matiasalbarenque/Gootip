import { z } from 'zod';

import type { CmsRole, CmsSession } from './cms-session';

import { authClient } from './auth-client';
import { authConfig } from './auth-config';
import { clearCmsSession, getCmsSession, setCmsSession } from './cms-session';

const FLOW_STORAGE_KEY = 'gootip-cms-oauth-flow';
const FLOW_LIFETIME_MS = 5 * 60 * 1000;
const getCmsCallback = () => new URL('/auth/callback', window.location.origin).href;

const flowSchema = z.object({
  state: z.string().min(1),
  verifier: z.string().min(43),
  expiresAt: z.number().int(),
});

const redirectResponseSchema = z.object({
  redirect: z.literal(true),
  url: z.url(),
});

const interactionRequiredSchema = z.enum([
  'login_required',
  'interaction_required',
  'consent_required',
  'account_selection_required',
]);

const signInResponseSchema = z.object({ url: z.url() });
const pendingResponseSchema = z.object({
  twoFactorRedirect: z.literal(true),
  twoFactorMethods: z.array(z.string()).refine((methods) => methods.includes('otp')),
});
let pendingOtp: { state: string; verifier: string; oauthQuery: string; expiresAt: number } | null =
  null;

export const cancelCmsOtp = () => {
  pendingOtp = null;
  sessionStorage.removeItem(FLOW_STORAGE_KEY);
};

const getPendingOtp = () => {
  if (!pendingOtp || pendingOtp.expiresAt <= Date.now()) {
    cancelCmsOtp();
    throw new Error('Your sign-in attempt expired. Start again.');
  }
  return pendingOtp;
};

const otpRequest = async (path: string, body: Record<string, string>) => {
  getPendingOtp();
  const response = await fetch(new URL(`/api/auth/two-factor/${path}`, authConfig.authOrigin), {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', Accept: 'application/json' },
    credentials: 'include',
    cache: 'no-store',
    redirect: 'error',
    signal: AbortSignal.timeout(10_000),
    body: JSON.stringify(body),
  }).catch(() => null);
  if (!response) throw new Error('Authentication is unavailable. Please try again.');
  const data = await parseJson(response);
  if (!response.ok) {
    const parsed = z
      .object({ code: z.string().optional(), retryAfter: z.number().optional() })
      .safeParse(data);
    const code = parsed.success ? parsed.data.code : undefined;
    if (
      code === 'CMS_OTP_CHALLENGE_EXPIRED' ||
      code === 'CMS_OTP_ATTEMPTS_EXHAUSTED' ||
      code === 'INVALID_TWO_FACTOR_COOKIE'
    ) {
      cancelCmsOtp();
      throw new Error('Your sign-in attempt expired or has too many incorrect codes. Start again.');
    }
    if (code === 'INVALID_CODE') throw new Error('That code is incorrect. Please try again.');
    if (code === 'OTP_HAS_EXPIRED') throw new Error('That code expired. Request a new code.');
    if (response.status === 429) throw new Error('Please wait before requesting another code.');
    if (response.status >= 500) throw new Error('Could not send the code. Please try again.');
    throw new Error('Could not verify your sign-in. Please try again.');
  }
  return data;
};

export const sendCmsOtp = async () => {
  const result = await otpRequest('send-otp', {});
  return z.object({ status: z.literal(true), destination: z.string().min(1) }).parse(result)
    .destination;
};

export const verifyCmsOtp = async (code: string) => {
  const attempt = getPendingOtp();
  const result = signInResponseSchema.parse(
    await otpRequest('verify-otp', { code, oauth_query: attempt.oauthQuery }),
  );
  const callback = new URL(result.url);
  validateCallback(callback, attempt.state);
  sessionStorage.setItem(
    FLOW_STORAGE_KEY,
    JSON.stringify({
      state: attempt.state,
      verifier: attempt.verifier,
      expiresAt: attempt.expiresAt,
    }),
  );
  pendingOtp = null;
  return `${callback.pathname}${callback.search}`;
};

const tokenResponseSchema = z.object({
  access_token: z.string().min(1),
  expires_in: z.number().int().positive(),
});

const accessTokenClaimsSchema = z.object({
  aud: z.union([z.string(), z.array(z.string())]),
  exp: z.number().int().positive(),
  iss: z.url(),
  role: z.enum(['user', 'editor', 'admin']),
});

const bytesToBase64Url = (bytes: Uint8Array) => {
  let binary = '';
  for (const byte of bytes) binary += String.fromCharCode(byte);
  return btoa(binary).replaceAll('+', '-').replaceAll('/', '_').replace(/=+$/, '');
};

const randomBase64Url = (byteLength: number) => {
  const bytes = crypto.getRandomValues(new Uint8Array(byteLength));
  return bytesToBase64Url(bytes);
};

const createPkceAttempt = () => ({ state: randomBase64Url(32), verifier: randomBase64Url(32) });

const createChallenge = async (verifier: string) => {
  const digest = await crypto.subtle.digest('SHA-256', new TextEncoder().encode(verifier));
  return bytesToBase64Url(new Uint8Array(digest));
};

const parseJson = async (response: Response): Promise<unknown> => response.json().catch(() => null);

const makeAuthorizeUrl = async (state: string, verifier: string) => {
  const query = new URLSearchParams({
    client_id: authConfig.clientId,
    redirect_uri: getCmsCallback(),
    resource: authConfig.resource,
    response_type: 'code',
    scope: 'openid profile',
    state,
    nonce: randomBase64Url(32),
    code_challenge: await createChallenge(verifier),
    code_challenge_method: 'S256',
  });
  return new URL(`/api/auth/oauth2/authorize?${query}`, authConfig.authOrigin);
};

const validateLoginRedirect = (candidate: URL, state: string) => {
  if (
    candidate.pathname !== '/login' ||
    candidate.username ||
    candidate.password ||
    candidate.hash ||
    candidate.searchParams.get('client_id') !== authConfig.clientId ||
    candidate.searchParams.get('redirect_uri') !== getCmsCallback() ||
    candidate.searchParams.get('resource') !== authConfig.resource ||
    candidate.searchParams.get('state') !== state
  ) {
    throw new Error('Auth returned an invalid authorization request.');
  }
  return candidate.search.slice(1);
};

const validateCallbackIdentity = (candidate: URL, state: string) => {
  if (
    candidate.origin !== window.location.origin ||
    `${candidate.origin}${candidate.pathname}` !== getCmsCallback() ||
    candidate.hash ||
    candidate.username ||
    candidate.password ||
    candidate.searchParams.getAll('state').length !== 1 ||
    candidate.searchParams.get('state') !== state ||
    candidate.searchParams.getAll('iss').length !== 1 ||
    candidate.searchParams.get('iss') !== authConfig.authOrigin
  ) {
    throw new Error('This sign-in callback is invalid or expired. Start again from login.');
  }
};

const validateCallback = (candidate: URL, state: string) => {
  validateCallbackIdentity(candidate, state);
  if (
    candidate.searchParams.getAll('code').length !== 1 ||
    !candidate.searchParams.get('code') ||
    candidate.searchParams.has('error')
  ) {
    throw new Error('This sign-in callback is invalid or expired. Start again from login.');
  }
  return candidate.searchParams.get('code')!;
};

const decodeClaims = (accessToken: string) => {
  const parts = accessToken.split('.');
  if (parts.length !== 3) throw new Error('Auth returned an invalid access token.');
  const payload = parts[1].replaceAll('-', '+').replaceAll('_', '/');
  const paddedPayload = payload.padEnd(Math.ceil(payload.length / 4) * 4, '=');
  const decoded = JSON.parse(atob(paddedPayload)) as unknown;
  return accessTokenClaimsSchema.parse(decoded);
};

export const beginCmsOAuthSignIn = async (credentials: { email: string; password: string }) => {
  cancelCmsOtp();
  if (!authConfig.clientId) {
    throw new Error('CMS sign-in is not configured. Register the local OAuth client first.');
  }
  const { state, verifier } = createPkceAttempt();
  const authorizeUrl = await makeAuthorizeUrl(state, verifier);
  const authorizeResponse = await fetch(authorizeUrl, {
    headers: { Accept: 'application/json' },
    cache: 'no-store',
    credentials: 'omit',
    redirect: 'manual',
    signal: AbortSignal.timeout(10_000),
  });
  if (!authorizeResponse.ok) throw new Error('Auth could not start the sign-in request.');

  const authorizationRedirect = redirectResponseSchema.parse(await parseJson(authorizeResponse));
  const loginUrl = new URL(authorizationRedirect.url);
  if (loginUrl.origin !== 'http://localhost:3001') {
    throw new Error('Auth returned an unexpected login page.');
  }
  const oauthQuery = validateLoginRedirect(loginUrl, state);
  const { data, error } = await authClient.signIn.email(credentials, {
    body: { oauth_query: oauthQuery },
    redirect: 'manual',
    signal: AbortSignal.timeout(10_000),
  });
  if (error) {
    if (error.status === 429) {
      throw new Error('Too many attempts. Please wait and try again.');
    }
    if (error.status >= 500) {
      throw new Error('Authentication is unavailable. Please try again.');
    }
    throw new Error('Could not sign in with those credentials.');
  }

  if (pendingResponseSchema.safeParse(data).success) {
    const signedExpiry = Number(loginUrl.searchParams.get('exp')) * 1000;
    pendingOtp = {
      state,
      verifier,
      oauthQuery,
      expiresAt: Math.min(
        Date.now() + 10 * 60_000,
        Number.isFinite(signedExpiry) && signedExpiry > 0
          ? signedExpiry
          : Date.now() + FLOW_LIFETIME_MS,
      ),
    };
    return null;
  }
  const signInResult = signInResponseSchema.parse(data);
  const callbackUrl = new URL(signInResult.url);
  validateCallback(callbackUrl, state);
  sessionStorage.setItem(
    FLOW_STORAGE_KEY,
    JSON.stringify({ state, verifier, expiresAt: Date.now() + FLOW_LIFETIME_MS }),
  );
  return `${callbackUrl.pathname}${callbackUrl.search}`;
};

let callbackExchange: Promise<{ role: CmsRole }> | null = null;

const exchangeAuthorizationCode = (code: string, verifier: string) =>
  fetch(new URL('/api/auth/oauth2/token', authConfig.authOrigin), {
    method: 'POST',
    headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
    body: new URLSearchParams({
      grant_type: 'authorization_code',
      code,
      code_verifier: verifier,
      redirect_uri: getCmsCallback(),
      client_id: authConfig.clientId,
    }),
    cache: 'no-store',
    credentials: 'omit',
    redirect: 'error',
    signal: AbortSignal.timeout(10_000),
  });

const readTokenSession = async (response: Response): Promise<CmsSession> => {
  const tokens = tokenResponseSchema.parse(await parseJson(response));
  const claims = decodeClaims(tokens.access_token);
  const audiences = typeof claims.aud === 'string' ? [claims.aud] : claims.aud;
  if (claims.iss !== authConfig.authOrigin || !audiences.includes(authConfig.resource)) {
    throw new Error('Auth returned an access token for an unexpected issuer or resource.');
  }
  const expiresAt = Math.min(Date.now() + tokens.expires_in * 1000, claims.exp * 1000);
  if (expiresAt <= Date.now()) throw new Error('Auth returned an expired access token.');

  return {
    accessToken: tokens.access_token,
    expiresAt,
    role: claims.role,
  };
};

type SilentAuthorizationResult =
  | { status: 'authorized'; session: CmsSession }
  | { status: 'interaction-required' | 'unavailable' | 'invalid' };

const authorizeCmsSessionSilently = async (): Promise<SilentAuthorizationResult> => {
  if (!authConfig.clientId) return { status: 'invalid' };

  const { state, verifier } = createPkceAttempt();
  const authorizeUrl = await makeAuthorizeUrl(state, verifier);
  authorizeUrl.searchParams.set('prompt', 'none');
  const response = await fetch(authorizeUrl, {
    headers: { Accept: 'application/json' },
    credentials: 'include',
    cache: 'no-store',
    redirect: 'manual',
    signal: AbortSignal.timeout(10_000),
  }).catch(() => null);
  if (!response || response.status >= 500 || response.status === 429)
    return { status: 'unavailable' };
  if (!response.ok) return { status: 'invalid' };

  try {
    const { url } = redirectResponseSchema.parse(await parseJson(response));
    const callback = new URL(url);
    if (callback.searchParams.has('error')) {
      validateCallbackIdentity(callback, state);
      const errors = callback.searchParams.getAll('error');
      if (
        errors.length === 1 &&
        interactionRequiredSchema.safeParse(errors[0]).success &&
        !callback.searchParams.has('code')
      ) {
        return { status: 'interaction-required' };
      }
      return { status: 'invalid' };
    }

    const code = validateCallback(callback, state);
    const tokens = await exchangeAuthorizationCode(code, verifier).catch(() => null);
    if (!tokens || tokens.status >= 500 || tokens.status === 429) return { status: 'unavailable' };
    if (!tokens.ok) return { status: 'invalid' };

    return { status: 'authorized', session: await readTokenSession(tokens) };
  } catch {
    return { status: 'invalid' };
  }
};

const authorizationListeners = new Set<(result: SilentAuthorizationResult) => void>();
let pendingAuthorization: Promise<SilentAuthorizationResult> | null = null;

export const invalidateCmsAuthorization = () => {
  pendingAuthorization = null;
};

export const subscribeToCmsAuthorization = (
  listener: (result: SilentAuthorizationResult) => void,
) => {
  authorizationListeners.add(listener);
  return () => {
    authorizationListeners.delete(listener);
  };
};

export const renewCmsSession = (): Promise<SilentAuthorizationResult> => {
  if (pendingAuthorization) return pendingAuthorization;

  const previousSession = getCmsSession();
  const request = authorizeCmsSessionSilently()
    .catch((): SilentAuthorizationResult => ({ status: 'invalid' }))
    .then((result): SilentAuthorizationResult => {
      if (pendingAuthorization !== request || getCmsSession() !== previousSession) {
        return { status: 'invalid' };
      }
      if (result.status === 'authorized' && result.session.role !== 'user') {
        setCmsSession(result.session);
      } else if (result.status !== 'unavailable') {
        clearCmsSession();
      }
      authorizationListeners.forEach((listener) => listener(result));
      return result;
    })
    .finally(() => {
      if (pendingAuthorization === request) pendingAuthorization = null;
    });
  pendingAuthorization = request;
  return request;
};

export const getCmsSessionForRequest = async (): Promise<SilentAuthorizationResult> => {
  const session = getCmsSession();
  if (!session || session.role === 'user') return { status: 'interaction-required' };
  if (session.expiresAt > Date.now()) return { status: 'authorized', session };
  return renewCmsSession();
};

const exchangeCallback = async (): Promise<{ role: CmsRole }> => {
  const stored = sessionStorage.getItem(FLOW_STORAGE_KEY);
  sessionStorage.removeItem(FLOW_STORAGE_KEY);
  const flow = flowSchema.safeParse(stored ? (JSON.parse(stored) as unknown) : null);
  if (!flow.success || flow.data.expiresAt <= Date.now()) {
    throw new Error('This sign-in callback is invalid or expired. Start again from login.');
  }

  const callbackUrl = new URL(window.location.href);
  const code = validateCallback(callbackUrl, flow.data.state);
  const response = await exchangeAuthorizationCode(code, flow.data.verifier);
  if (!response.ok) throw new Error('Auth could not complete the sign-in request.');

  const session = await readTokenSession(response);
  if (session.role !== 'user') setCmsSession(session);
  return { role: session.role };
};

export const completeCmsOAuthCallback = () => {
  callbackExchange ??= exchangeCallback();
  return callbackExchange;
};
