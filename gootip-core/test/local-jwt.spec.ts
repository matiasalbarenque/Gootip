import { exportJWK, generateKeyPair, SignJWT, type JWTPayload } from 'jose';
import {
  afterEach,
  beforeAll,
  beforeEach,
  describe,
  expect,
  it,
  vi,
} from 'vitest';

import type { CatalogPrincipal } from '../src/config/auth/auth.js';
import {
  createLocalJwtMiddleware,
  localJwtOptionsFromEnv,
} from '../src/config/auth/local-jwt.js';

const issuer = 'http://auth.gootip.localhost:3000';
const audience = 'urn:gootip:core:local';
const jwksUrl = 'http://auth:3000/api/auth/jwks';
const keyId = 'fixture-key';
const fetchKeys = vi.fn<typeof fetch>();
let signingKey: CryptoKey;
let otherSigningKey: CryptoKey;

beforeAll(async () => {
  const { publicKey, privateKey } = await generateKeyPair('RS256');
  signingKey = privateKey;
  otherSigningKey = (await generateKeyPair('RS256')).privateKey;
  const jwk = {
    ...(await exportJWK(publicKey)),
    kid: keyId,
    alg: 'RS256',
    use: 'sig',
  };
  fetchKeys.mockImplementation(async () => Response.json({ keys: [jwk] }));
});

beforeEach(() => vi.stubGlobal('fetch', fetchKeys));
afterEach(() => vi.unstubAllGlobals());

const sign = (claims: JWTPayload, key = signingKey) =>
  new SignJWT({
    iss: issuer,
    aud: audience,
    exp: Math.floor(Date.now() / 1000) + 60,
    sub: 'fixture-user',
    role: 'editor',
    ...claims,
  })
    .setProtectedHeader({ alg: 'RS256', kid: keyId })
    .sign(key);

const authenticate = async (authorization?: string) => {
  const request: {
    headers: { authorization?: string };
    catalogPrincipal?: CatalogPrincipal;
  } = { headers: { authorization } };
  const next = vi.fn();
  await createLocalJwtMiddleware({ issuer, audience, jwksUrl })(
    request,
    undefined,
    next,
  );
  expect(next).toHaveBeenCalledOnce();
  return request.catalogPrincipal;
};

describe('local authorization configuration', () => {
  const env = {
    NODE_ENV: 'development',
    CORE_LOCAL_AUTH_ENABLED: 'true',
    CORE_LOCAL_AUTH_ISSUER: issuer,
    CORE_LOCAL_AUTH_AUDIENCE: audience,
    CORE_LOCAL_AUTH_JWKS_URL: jwksUrl,
  };

  it('requires explicit opt-in for the local server', () => {
    expect(
      localJwtOptionsFromEnv({ ...env, CORE_LOCAL_AUTH_ENABLED: undefined }),
    ).toBeUndefined();
    expect(localJwtOptionsFromEnv(env)).toEqual({ issuer, audience, jwksUrl });
  });

  it('rejects enablement outside development and incomplete configuration', () => {
    expect(() =>
      localJwtOptionsFromEnv({ ...env, NODE_ENV: 'production' }),
    ).toThrow('NODE_ENV=development');
    expect(() =>
      localJwtOptionsFromEnv({ ...env, CORE_LOCAL_AUTH_JWKS_URL: undefined }),
    ).toThrow('JWKS URL');
  });
});

describe('local JWT authentication', () => {
  it('reads keys from the configured endpoint and preserves the verified role', async () => {
    const token = await sign({});
    await expect(authenticate(`Bearer ${token}`)).resolves.toEqual({
      subject: 'fixture-user',
      role: 'editor',
    });
    expect(fetchKeys.mock.calls[0]?.[0].toString()).toBe(jwksUrl);
  });

  it('does not fetch keys without a bearer token', async () => {
    await expect(authenticate()).resolves.toBeUndefined();
    await expect(authenticate('Basic fixture')).resolves.toBeUndefined();
    expect(fetchKeys).not.toHaveBeenCalled();
  });

  it.each([
    { iss: 'http://other.localhost' },
    { aud: 'wrong-resource' },
    { exp: 1 },
    { exp: undefined },
    { sub: undefined },
    { sub: '   ' },
  ])('rejects invalid claims %j', async (claims) => {
    const token = await sign(claims);
    await expect(authenticate(`Bearer ${token}`)).resolves.toBeUndefined();
  });

  it('rejects tokens signed with a different key', async () => {
    const token = await sign({}, otherSigningKey);
    await expect(authenticate(`Bearer ${token}`)).resolves.toBeUndefined();
  });

  it('passes a regular user to the existing role guard without elevation', async () => {
    const token = await sign({ role: 'user' });
    await expect(authenticate(`Bearer ${token}`)).resolves.toEqual({
      subject: 'fixture-user',
      role: 'user',
    });
  });

  it('accepts the email OTP method only from a valid signed access token', async () => {
    const verified = await sign({ gootip_email_otp: 'email_otp' });
    await expect(authenticate(`Bearer ${verified}`)).resolves.toMatchObject({
      emailOtpVerified: true,
    });
    const otherFactor = await sign({ gootip_email_otp: true });
    await expect(
      authenticate(`Bearer ${otherFactor}`),
    ).resolves.not.toHaveProperty('emailOtpVerified');
    const invalidSignature = await sign(
      { gootip_email_otp: 'email_otp' },
      otherSigningKey,
    );
    await expect(
      authenticate(`Bearer ${invalidSignature}`),
    ).resolves.toBeUndefined();
  });

  it('leaves requests unauthenticated if Auth cannot serve keys', async () => {
    fetchKeys.mockResolvedValueOnce(new Response(null, { status: 503 }));
    const token = await sign({});
    await expect(authenticate(`Bearer ${token}`)).resolves.toBeUndefined();
  });
});
