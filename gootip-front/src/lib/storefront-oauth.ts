import 'server-only';
import { createHash, randomBytes } from 'node:crypto';

import { createRemoteJWKSet, errors, jwtVerify } from 'jose';
import { z } from 'zod';

import { ENV } from '@/constants/env';

const issuer = new URL(ENV.NEXT_PUBLIC_BETTER_AUTH_URL).origin;
const signingKeys = createRemoteJWKSet(new URL('/api/auth/jwks', issuer));

export const storefrontOAuthEnabled = () => Boolean(process.env.STOREFRONT_OAUTH_CLIENT_ID);

const originSchema = z.url({ protocol: /^https$/ }).transform((url) => new URL(url).origin);
const configSchema = z.object({
  origin: originSchema,
  clientId: z.string().min(1),
  clientSecret: z.string().min(1),
  resource: z.url(),
});
export const callbackPath = '/api/auth/callback';
export const flowCookie = 'gootip_oauth_flow';
export const flowLifetime = 60;
export const flowSchema = z.object({
  state: z.string(),
  verifier: z.string(),
  expiresAt: z.number().int(),
});

export const oauthConfig = () => {
  const config = configSchema.parse({
    origin: process.env.STOREFRONT_ORIGIN,
    clientId: process.env.STOREFRONT_OAUTH_CLIENT_ID,
    clientSecret: process.env.STOREFRONT_OAUTH_CLIENT_SECRET,
    resource: process.env.STOREFRONT_OAUTH_RESOURCE,
  });
  return {
    ...config,
    issuer,
    callback: new URL(callbackPath, config.origin),
  };
};

export const credentialsSchema = z.discriminatedUnion('mode', [
  z.object({ mode: z.literal('sign-in'), email: z.email(), password: z.string().min(1) }),
  z.object({
    mode: z.literal('sign-up'),
    email: z.email(),
    password: z.string().min(1),
    name: z.string().trim().min(1),
  }),
]);

type Config = ReturnType<typeof oauthConfig>;

export const checkStorefrontAccessToken = async (config: Config, accessToken: string) => {
  try {
    const { payload } = await jwtVerify(accessToken, signingKeys, {
      algorithms: ['RS256'],
      issuer: config.issuer,
      audience: config.resource,
      requiredClaims: ['exp'],
    });
    return payload.role === 'user' ? 'allowed' : 'denied';
  } catch (error) {
    return error instanceof errors.JWTExpired ? 'expired' : 'denied';
  }
};

export const matchesCallback = (candidate: URL, config: Config, state: string) =>
  candidate.origin === config.origin &&
  candidate.pathname === callbackPath &&
  !candidate.hash &&
  !candidate.username &&
  !candidate.password &&
  candidate.searchParams.getAll('state').length === 1 &&
  candidate.searchParams.get('state') === state &&
  candidate.searchParams.getAll('iss').length === 1 &&
  candidate.searchParams.get('iss') === config.issuer &&
  candidate.searchParams.getAll('code').length === 1 &&
  Boolean(candidate.searchParams.get('code')) &&
  !candidate.searchParams.has('error');

export const authorizeWithEmail = async (
  config: Config,
  credentials: z.infer<typeof credentialsSchema>,
) => {
  const state = randomBytes(32).toString('base64url');
  const verifier = randomBytes(32).toString('base64url');
  const authorize = new URL('/api/auth/oauth2/authorize', config.issuer);
  authorize.search = new URLSearchParams({
    client_id: config.clientId,
    redirect_uri: config.callback.href,
    resource: config.resource,
    response_type: 'code',
    scope: 'openid profile offline_access',
    state,
    nonce: randomBytes(32).toString('base64url'),
    code_challenge: createHash('sha256').update(verifier).digest('base64url'),
    code_challenge_method: 'S256',
  }).toString();
  const start = await fetch(authorize, {
    redirect: 'manual',
    cache: 'no-store',
    headers: { Accept: 'application/json' },
  });
  if (!start.ok) throw new Error('Missing OAuth authorization redirect.');
  const location = z.object({ redirect: z.literal(true), url: z.url() }).parse(await start.json());
  const form = new URL(location.url);
  if (form.origin !== config.origin || form.pathname !== '/login' || !form.search) {
    throw new Error('Invalid OAuth authorization redirect.');
  }

  const { mode, ...fields } = credentials;
  const response = await fetch(new URL(`/api/auth/${mode}/email`, config.issuer), {
    method: 'POST',
    redirect: 'manual',
    cache: 'no-store',
    headers: {
      'Content-Type': 'application/json',
      Accept: 'application/json',
      Origin: config.origin,
    },
    body: JSON.stringify({ ...fields, oauth_query: form.search.slice(1) }),
  });
  if (!response.ok) return { status: response.status };
  const { url } = z.object({ url: z.url() }).parse(await response.json());
  const redirect = new URL(url);
  if (!matchesCallback(redirect, config, state)) throw new Error('Invalid OAuth callback.');
  return {
    status: 200,
    redirect: `${redirect.pathname}${redirect.search}`,
    flow: { state, verifier, expiresAt: Date.now() + flowLifetime * 1000 },
  };
};

const tokensSchema = z.object({
  access_token: z.string().min(1),
  expires_in: z.number().int().positive(),
  refresh_token: z.string().min(1),
});

const requestTokens = async (config: Config, fields: Record<string, string>) => {
  const escape = (value: string) =>
    new URLSearchParams({ value }).toString().slice('value='.length);
  const secret = Buffer.from(`${escape(config.clientId)}:${escape(config.clientSecret)}`).toString(
    'base64',
  );
  const response = await fetch(new URL('/api/auth/oauth2/token', config.issuer), {
    method: 'POST',
    redirect: 'error',
    cache: 'no-store',
    signal: AbortSignal.timeout(10_000),
    headers: { Authorization: `Basic ${secret}` },
    body: new URLSearchParams(fields),
  });
  if (!response.ok) {
    const error = z
      .object({ error: z.string() })
      .safeParse(await response.json().catch(() => null));
    if (response.status === 400 && error.data?.error === 'invalid_grant') return null;
    throw new Error('OAuth token request failed.');
  }

  const tokens = tokensSchema.parse(await response.json());
  return {
    accessToken: tokens.access_token,
    accessTokenExpiresAt: Date.now() + tokens.expires_in * 1000,
    refreshToken: tokens.refresh_token,
  };
};

export const exchangeCode = async (config: Config, code: string, verifier: string) => {
  const tokens = await requestTokens(config, {
    grant_type: 'authorization_code',
    code,
    code_verifier: verifier,
    redirect_uri: config.callback.href,
  });
  if (!tokens) throw new Error('OAuth code exchange failed.');
  return { ...tokens, expiresAt: Date.now() + 7 * 24 * 60 * 60 * 1000 };
};

const userInfoSchema = z.object({
  sub: z.string().min(1),
  name: z.string().trim().min(1).optional(),
});

export const fetchUserName = async (config: Config, accessToken: string) => {
  const response = await fetch(new URL('/api/auth/oauth2/userinfo', config.issuer), {
    cache: 'no-store',
    signal: AbortSignal.timeout(10_000),
    headers: { Authorization: `Bearer ${accessToken}` },
  });
  if (!response.ok) throw new Error('OAuth userinfo request failed.');
  const userInfo = userInfoSchema.parse(await response.json());
  return userInfo.name;
};

export const refreshTokens = (config: Config, refreshToken: string) =>
  requestTokens(config, {
    grant_type: 'refresh_token',
    refresh_token: refreshToken,
  });

export const revokeRefreshToken = async (config: Config, refreshToken: string) => {
  const escape = (value: string) =>
    new URLSearchParams({ value }).toString().slice('value='.length);
  const secret = Buffer.from(`${escape(config.clientId)}:${escape(config.clientSecret)}`).toString(
    'base64',
  );
  const response = await fetch(new URL('/api/auth/oauth2/revoke', config.issuer), {
    method: 'POST',
    redirect: 'error',
    cache: 'no-store',
    signal: AbortSignal.timeout(10_000),
    headers: { Authorization: `Basic ${secret}` },
    body: new URLSearchParams({ token: refreshToken, token_type_hint: 'refresh_token' }),
  });
  if (!response.ok) throw new Error('OAuth refresh-token revocation failed.');
};
