import { z } from 'zod';

import type { CmsRole, CmsSession } from './cms-session';

import { authConfig, cmsCallback } from './auth-config';
import { setCmsSession } from './cms-session';

const FLOW_STORAGE_KEY = 'gootip-cms-oauth-flow';
const FLOW_LIFETIME_MS = 5 * 60 * 1000;

const flowSchema = z.object({
  state: z.string().min(1),
  verifier: z.string().min(43),
  expiresAt: z.number().int(),
});

const redirectResponseSchema = z.object({
  redirect: z.literal(true),
  url: z.url(),
});

const signInResponseSchema = z.object({ url: z.url() });

const tokenResponseSchema = z.object({
  access_token: z.string().min(1),
  expires_in: z.number().int().positive(),
});

const accessTokenClaimsSchema = z.object({
  aud: z.union([z.string(), z.array(z.string())]),
  exp: z.number().int().positive(),
  iss: z.string().url(),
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

const createChallenge = async (verifier: string) => {
  const digest = await crypto.subtle.digest('SHA-256', new TextEncoder().encode(verifier));
  return bytesToBase64Url(new Uint8Array(digest));
};

const parseJson = async (response: Response): Promise<unknown> => response.json().catch(() => null);

const makeAuthorizeUrl = async (state: string, verifier: string) => {
  const query = new URLSearchParams({
    client_id: authConfig.clientId,
    redirect_uri: cmsCallback,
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
    candidate.searchParams.get('redirect_uri') !== cmsCallback ||
    candidate.searchParams.get('resource') !== authConfig.resource ||
    candidate.searchParams.get('state') !== state
  ) {
    throw new Error('Auth returned an invalid authorization request.');
  }
  return candidate.search.slice(1);
};

const validateCallback = (candidate: URL, state: string) => {
  if (
    candidate.origin !== window.location.origin ||
    `${candidate.origin}${candidate.pathname}` !== cmsCallback ||
    candidate.hash ||
    candidate.username ||
    candidate.password ||
    candidate.searchParams.getAll('state').length !== 1 ||
    candidate.searchParams.get('state') !== state ||
    candidate.searchParams.getAll('iss').length !== 1 ||
    candidate.searchParams.get('iss') !== authConfig.authOrigin ||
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
  const state = randomBase64Url(32);
  const verifier = randomBase64Url(32);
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
  const signInResponse = await fetch(new URL('/api/auth/sign-in/email', authConfig.authOrigin), {
    method: 'POST',
    headers: { Accept: 'application/json', 'Content-Type': 'application/json' },
    body: JSON.stringify({ ...credentials, oauth_query: oauthQuery }),
    cache: 'no-store',
    credentials: 'include',
    redirect: 'manual',
    signal: AbortSignal.timeout(10_000),
  });
  if (!signInResponse.ok) {
    if (signInResponse.status === 429) {
      throw new Error('Too many attempts. Please wait and try again.');
    }
    if (signInResponse.status >= 500) {
      throw new Error('Authentication is unavailable. Please try again.');
    }
    throw new Error('Could not sign in with those credentials.');
  }

  const signInResult = signInResponseSchema.parse(await parseJson(signInResponse));
  const callbackUrl = new URL(signInResult.url);
  validateCallback(callbackUrl, state);
  sessionStorage.setItem(
    FLOW_STORAGE_KEY,
    JSON.stringify({ state, verifier, expiresAt: Date.now() + FLOW_LIFETIME_MS }),
  );
  return `${callbackUrl.pathname}${callbackUrl.search}`;
};

let callbackExchange: Promise<{ role: CmsRole }> | null = null;

const exchangeCallback = async (): Promise<{ role: CmsRole }> => {
  const stored = sessionStorage.getItem(FLOW_STORAGE_KEY);
  sessionStorage.removeItem(FLOW_STORAGE_KEY);
  const flow = flowSchema.safeParse(stored ? (JSON.parse(stored) as unknown) : null);
  if (!flow.success || flow.data.expiresAt <= Date.now()) {
    throw new Error('This sign-in callback is invalid or expired. Start again from login.');
  }

  const callbackUrl = new URL(window.location.href);
  const code = validateCallback(callbackUrl, flow.data.state);
  const response = await fetch(new URL('/api/auth/oauth2/token', authConfig.authOrigin), {
    method: 'POST',
    headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
    body: new URLSearchParams({
      grant_type: 'authorization_code',
      client_id: authConfig.clientId,
      code,
      code_verifier: flow.data.verifier,
      redirect_uri: cmsCallback,
    }),
    cache: 'no-store',
    credentials: 'omit',
    redirect: 'error',
    signal: AbortSignal.timeout(10_000),
  });
  if (!response.ok) throw new Error('Auth could not complete the sign-in request.');

  const tokens = tokenResponseSchema.parse(await parseJson(response));
  const claims = decodeClaims(tokens.access_token);
  const audiences = typeof claims.aud === 'string' ? [claims.aud] : claims.aud;
  if (claims.iss !== authConfig.authOrigin || !audiences.includes(authConfig.resource)) {
    throw new Error('Auth returned an access token for an unexpected issuer or resource.');
  }
  const expiresAt = Math.min(Date.now() + tokens.expires_in * 1000, claims.exp * 1000);
  if (expiresAt <= Date.now()) throw new Error('Auth returned an expired access token.');

  const session: CmsSession = {
    accessToken: tokens.access_token,
    expiresAt,
    role: claims.role,
  };
  setCmsSession(session);
  return { role: session.role };
};

export const completeCmsOAuthCallback = () => {
  callbackExchange ??= exchangeCallback();
  return callbackExchange;
};
