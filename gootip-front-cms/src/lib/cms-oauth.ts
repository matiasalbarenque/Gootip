import { z } from 'zod';

import type { CmsRole, CmsSession } from './cms-session';

import { authClient } from './auth-client';
import { authConfig } from './auth-config';
import { clearCmsSession, getCmsSession, setCmsSession, takeCmsSessionExpiry } from './cms-session';

const FLOW_STORAGE_KEY = 'gootip-cms-oauth-flow';
const FLOW_LIFETIME_MS = 5 * 60 * 1000;
const getCmsCallback = () => new URL('/auth/callback', window.location.origin).href;

const flowSchema = z.object({
  state: z.string().min(1),
  verifier: z.string().min(43),
  expiresAt: z.number().int(),
  restore: z
    .object({
      returnTo: z.string().regex(/^\/(?![\\/])/),
      expiresAt: z.number().int(),
    })
    .optional(),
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

const tokenResponseSchema = z.object({
  access_token: z.string().min(1),
  expires_in: z.number().int().positive(),
  refresh_token: z.string().min(1).optional(),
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

const makeAuthorizeUrl = async (
  state: string,
  verifier: string,
  scope = authConfig.refreshEnabled ? 'openid profile offline_access' : 'openid profile',
) => {
  const query = new URLSearchParams({
    client_id: authConfig.clientId,
    redirect_uri: getCmsCallback(),
    resource: authConfig.resource,
    response_type: 'code',
    scope,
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

  const signInResult = signInResponseSchema.parse(data);
  const callbackUrl = new URL(signInResult.url);
  validateCallback(callbackUrl, state);
  sessionStorage.setItem(
    FLOW_STORAGE_KEY,
    JSON.stringify({ state, verifier, expiresAt: Date.now() + FLOW_LIFETIME_MS }),
  );
  return `${callbackUrl.pathname}${callbackUrl.search}`;
};

export const beginCmsSessionRestore = async () => {
  const currentUrl = new URL(window.location.href);
  const { pathname, search, hash } = currentUrl;
  if (
    getCmsSession() ||
    !authConfig.clientId ||
    pathname === '/login' ||
    currentUrl.origin + pathname === getCmsCallback()
  ) {
    return false;
  }

  const expiresAt = takeCmsSessionExpiry(authConfig.refreshEnabled);
  if (expiresAt === null) return false;

  const { state, verifier } = createPkceAttempt();
  const authorizeUrl = await makeAuthorizeUrl(state, verifier);
  authorizeUrl.searchParams.set('prompt', 'none');
  sessionStorage.setItem(
    FLOW_STORAGE_KEY,
    JSON.stringify({
      state,
      verifier,
      expiresAt: Date.now() + FLOW_LIFETIME_MS,
      restore: { returnTo: `${pathname}${search}${hash}`, expiresAt },
    }),
  );
  window.location.replace(authorizeUrl);
  return true;
};

type CallbackResult = { role: CmsRole | null; returnTo?: string };

let callbackExchange: Promise<CallbackResult> | null = null;

const postOAuthForm = (endpoint: 'token' | 'revoke', fields: Record<string, string>) =>
  fetch(new URL(`/api/auth/oauth2/${endpoint}`, authConfig.authOrigin), {
    method: 'POST',
    headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
    body: new URLSearchParams({ ...fields, client_id: authConfig.clientId }),
    cache: 'no-store',
    credentials: 'omit',
    redirect: 'error',
    signal: AbortSignal.timeout(10_000),
  });

const exchangeAuthorizationCode = (code: string, verifier: string) =>
  postOAuthForm('token', {
    grant_type: 'authorization_code',
    code,
    code_verifier: verifier,
    redirect_uri: getCmsCallback(),
  });

const readTokenSession = async (response: Response, deadline = Infinity): Promise<CmsSession> => {
  const tokens = tokenResponseSchema.parse(await parseJson(response));
  const claims = decodeClaims(tokens.access_token);
  const audiences = typeof claims.aud === 'string' ? [claims.aud] : claims.aud;
  if (claims.iss !== authConfig.authOrigin || !audiences.includes(authConfig.resource)) {
    throw new Error('Auth returned an access token for an unexpected issuer or resource.');
  }
  const expiresAt = Math.min(Date.now() + tokens.expires_in * 1000, claims.exp * 1000, deadline);
  if (expiresAt <= Date.now()) throw new Error('Auth returned an expired access token.');

  return {
    accessToken: tokens.access_token,
    expiresAt,
    role: claims.role,
    ...(authConfig.refreshEnabled &&
      tokens.refresh_token && { refreshToken: tokens.refresh_token }),
  };
};

type SilentAuthorizationResult =
  | { status: 'authorized'; session: CmsSession }
  | { status: 'interaction-required' | 'unavailable' | 'invalid' };

export const authorizeCmsSessionSilently = async (): Promise<SilentAuthorizationResult> => {
  if (!authConfig.clientId) return { status: 'invalid' };

  const { state, verifier } = createPkceAttempt();
  const authorizeUrl = await makeAuthorizeUrl(state, verifier, 'openid profile');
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

    const { accessToken, expiresAt, role } = await readTokenSession(tokens);
    return { status: 'authorized', session: { accessToken, expiresAt, role } };
  } catch {
    return { status: 'invalid' };
  }
};

const authorizationListeners = new Set<(result: SilentAuthorizationResult) => void>();
let pendingAuthorization: Promise<SilentAuthorizationResult> | null = null;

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
      if (getCmsSession() !== previousSession) return { status: 'invalid' };
      if (result.status === 'authorized' && result.session.role !== 'user') {
        setCmsSession(result.session);
      } else if (result.status !== 'unavailable') {
        clearCmsSession();
      }
      authorizationListeners.forEach((listener) => listener(result));
      return result;
    })
    .finally(() => {
      pendingAuthorization = null;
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

const exchangeCallback = async (): Promise<CallbackResult> => {
  const stored = sessionStorage.getItem(FLOW_STORAGE_KEY);
  sessionStorage.removeItem(FLOW_STORAGE_KEY);
  const flow = flowSchema.safeParse(stored ? (JSON.parse(stored) as unknown) : null);
  if (!flow.success || flow.data.expiresAt <= Date.now()) {
    throw new Error('This sign-in callback is invalid or expired. Start again from login.');
  }

  const callbackUrl = new URL(window.location.href);
  const { restore } = flow.data;
  if (restore && callbackUrl.searchParams.has('error')) {
    validateCallbackIdentity(callbackUrl, flow.data.state);
    return { role: null };
  }
  const code = validateCallback(callbackUrl, flow.data.state);
  const response = await exchangeAuthorizationCode(code, flow.data.verifier);
  if (!response.ok) throw new Error('Auth could not complete the sign-in request.');

  const session = await readTokenSession(
    response,
    authConfig.refreshEnabled ? undefined : restore?.expiresAt,
  );
  if (authConfig.refreshEnabled && !session.refreshToken) {
    throw new Error(
      'Auth did not issue a CMS refresh token. Check the OAuth client configuration.',
    );
  }
  setCmsSession(session);
  return restore ? { role: session.role, returnTo: restore.returnTo } : { role: session.role };
};

export const completeCmsOAuthCallback = () => {
  callbackExchange ??= exchangeCallback();
  return callbackExchange;
};

let pendingRefresh: { session: CmsSession; result: Promise<CmsSession | null> } | null = null;

const refreshCmsSession = async (session: CmsSession, refreshToken: string) => {
  const response = await postOAuthForm('token', {
    grant_type: 'refresh_token',
    refresh_token: refreshToken,
    resource: authConfig.resource,
  });
  if (!response.ok) return null;

  const next = await readTokenSession(response);
  if (!next.refreshToken || next.refreshToken === refreshToken) return null;
  if (getCmsSession() === session) setCmsSession(next);
  return next;
};

export const getValidCmsSession = async () => {
  const session = getCmsSession();
  if (!session || session.role === 'user') return null;
  if (session.expiresAt > Date.now()) return session;
  if (!session.refreshToken || !authConfig.refreshEnabled) return null;

  if (pendingRefresh?.session !== session) {
    const result = refreshCmsSession(session, session.refreshToken).catch(() => null);
    pendingRefresh = { session, result };
    void result.then((refreshed) => {
      if (refreshed && pendingRefresh?.result === result) pendingRefresh = null;
    });
  }
  const refreshed = await pendingRefresh.result;
  return refreshed && refreshed.role !== 'user' && getCmsSession() === refreshed ? refreshed : null;
};

export const revokeCmsSession = async () => {
  const session = getCmsSession();
  const result = pendingRefresh?.session === session ? pendingRefresh.result : null;
  if (result) pendingRefresh = null;
  clearCmsSession();
  const token = (await result)?.refreshToken ?? session?.refreshToken;
  if (!token) return;

  const response = await postOAuthForm('revoke', { token, token_type_hint: 'refresh_token' });
  if (!response.ok) throw new Error('Auth could not revoke the CMS refresh token.');
};
