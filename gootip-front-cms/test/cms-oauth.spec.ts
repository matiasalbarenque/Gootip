import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

const cmsOrigin = 'http://cms.gootip.localhost:5173';
const authOrigin = 'http://localhost:3000';
const callbackUri = `${cmsOrigin}/auth/callback`;
const clientId = 'test-cms-client';
const resource = 'urn:gootip:core:test';
const flowKey = 'gootip-cms-oauth-flow';
const now = Date.parse('2026-12-27T12:00:00Z');
const credentials = { email: 'editor@example.test', password: 'test-password' };
const flow = { state: 'test-state', verifier: 'v'.repeat(43), expiresAt: now + 60_000 };

const callbackUrl = (state = flow.state, issuer = authOrigin) =>
  `${callbackUri}?${new URLSearchParams({ code: 'test-code', state, iss: issuer })}`;

const fetchHttp = vi.fn<typeof fetch>();
const storage = new Map<string, string>();
const location = {
  origin: cmsOrigin,
  href: callbackUrl(),
  assign: vi.fn(),
  replace: vi.fn(),
};

beforeEach(() => {
  vi.resetModules();
  fetchHttp.mockReset();
  storage.clear();
  location.href = callbackUrl();
  location.assign.mockClear();
  location.replace.mockClear();
  vi.spyOn(Date, 'now').mockReturnValue(now);
  vi.stubEnv('VITE_AUTH_URL', authOrigin);
  vi.stubEnv('VITE_CMS_OAUTH_CLIENT_ID', clientId);
  vi.stubEnv('VITE_CMS_OAUTH_RESOURCE', resource);
  vi.stubGlobal('fetch', fetchHttp);
  vi.stubGlobal('window', { location });
  vi.stubGlobal('sessionStorage', {
    getItem: (key: string) => storage.get(key) ?? null,
    setItem: (key: string, value: string) => storage.set(key, value),
    removeItem: (key: string) => storage.delete(key),
  });
  vi.stubGlobal('localStorage', {
    setItem: vi.fn(),
  });
});

afterEach(() => {
  vi.restoreAllMocks();
  vi.unstubAllEnvs();
  vi.unstubAllGlobals();
});

const readRequest = (call: number) => {
  const [input, init] = fetchHttp.mock.calls[call];
  return new Request(input, init);
};

const mockAuthorization = () => {
  let signedQuery = '';
  let state = '';
  fetchHttp.mockImplementationOnce(async (input) => {
    const authorization = new URL(String(input)).searchParams;
    state = authorization.get('state')!;
    signedQuery = [
      'signature=sample%2bsignature%3d',
      `state=${encodeURIComponent(state)}`,
      `redirect_uri=${encodeURIComponent(callbackUri)}`,
      'scope=openid%20profile',
      `client_id=${clientId}`,
      `resource=${encodeURIComponent(resource)}`,
    ].join('&');
    return Response.json({ redirect: true, url: `http://localhost:3001/login?${signedQuery}` });
  });
  return { signedQuery: () => signedQuery, callback: () => callbackUrl(state) };
};

const claims = {
  aud: resource,
  exp: now / 1000 + 300,
  iss: authOrigin,
  role: 'editor',
};

const tokenResponse = (overrides: Partial<typeof claims> = {}) => {
  const payload = Buffer.from(JSON.stringify({ ...claims, ...overrides })).toString('base64url');
  const token = `header.${payload}.signature`;
  return {
    token,
    response: Response.json({ access_token: token, expires_in: 60 }),
  };
};

describe('CMS OAuth sign-in', () => {
  it('keeps the signed request in memory until OTP verification succeeds', async () => {
    const authorization = mockAuthorization();
    fetchHttp.mockResolvedValueOnce(
      Response.json({ twoFactorRedirect: true, twoFactorMethods: ['otp'] }),
    );
    fetchHttp.mockResolvedValueOnce(
      Response.json({ status: true, destination: 'e***@example.test' }),
    );
    fetchHttp.mockImplementationOnce(async () => Response.json({ url: authorization.callback() }));
    const { beginCmsOAuthSignIn, sendCmsOtp, verifyCmsOtp } = await import('../src/lib/cms-oauth');

    expect(await beginCmsOAuthSignIn(credentials)).toBeNull();
    expect(storage.size).toBe(0);
    expect(await sendCmsOtp()).toBe('e***@example.test');
    expect(await verifyCmsOtp('123456')).toBe(authorization.callback().slice(cmsOrigin.length));
    expect(await readRequest(3).json()).toEqual({
      code: '123456',
      oauth_query: authorization.signedQuery(),
    });
    expect(storage.has(flowKey)).toBe(true);
    expect(storage.get(flowKey)).not.toContain('123456');
  });

  it('keeps the pending challenge retryable after a delivery failure', async () => {
    mockAuthorization();
    fetchHttp.mockResolvedValueOnce(
      Response.json({ twoFactorRedirect: true, twoFactorMethods: ['otp'] }),
    );
    fetchHttp.mockResolvedValueOnce(
      Response.json({ code: 'CMS_OTP_DELIVERY_RETRY' }, { status: 503 }),
    );
    fetchHttp.mockResolvedValueOnce(
      Response.json({ status: true, destination: 'e***@example.test' }),
    );
    const { beginCmsOAuthSignIn, sendCmsOtp, cancelCmsOtp } = await import('../src/lib/cms-oauth');
    await beginCmsOAuthSignIn(credentials);
    await expect(sendCmsOtp()).rejects.toThrow('Could not send the code');
    await expect(sendCmsOtp()).resolves.toBe('e***@example.test');
    cancelCmsOtp();
    await expect(sendCmsOtp()).rejects.toThrow('expired');
  });

  it('posts the original signed query and saves matching PKCE data before returning the callback', async () => {
    const authorization = mockAuthorization();
    fetchHttp.mockImplementationOnce(async () => {
      expect(storage.size).toBe(0);
      return Response.json({ redirect: true, url: authorization.callback() });
    });
    const { beginCmsOAuthSignIn } = await import('../src/lib/cms-oauth');

    const destination = await beginCmsOAuthSignIn(credentials);

    expect(fetchHttp).toHaveBeenCalledTimes(2);
    const authorize = readRequest(0);
    const authorizeUrl = new URL(authorize.url);
    expect(authorizeUrl.origin + authorizeUrl.pathname).toBe(
      `${authOrigin}/api/auth/oauth2/authorize`,
    );
    expect(authorize.method).toBe('GET');
    expect(authorize.credentials).toBe('omit');
    expect(authorize.cache).toBe('no-store');
    expect(authorize.redirect).toBe('manual');
    expect(Object.fromEntries(authorizeUrl.searchParams)).toMatchObject({
      client_id: clientId,
      redirect_uri: callbackUri,
      resource,
      response_type: 'code',
      scope: 'openid profile',
      code_challenge_method: 'S256',
    });

    const signIn = readRequest(1);
    expect(signIn.url).toBe(`${authOrigin}/api/auth/sign-in/email`);
    expect(signIn.method).toBe('POST');
    expect(signIn.credentials).toBe('include');
    expect(signIn.cache).toBe('no-store');
    expect(signIn.redirect).toBe('manual');
    expect(signIn.headers.get('Content-Type')).toContain('application/json');
    expect(await signIn.json()).toEqual({
      ...credentials,
      oauth_query: authorization.signedQuery(),
    });

    expect(destination).toBe(authorization.callback().slice(cmsOrigin.length));
    expect([...storage.keys()]).toEqual([flowKey]);
    const saved = JSON.parse(storage.get(flowKey)!);
    expect(saved.state).toBe(authorizeUrl.searchParams.get('state'));
    expect(saved.expiresAt).toBe(now + 5 * 60_000);
    expect(saved.verifier).toMatch(/^[\w-]{43}$/);
    const digest = await crypto.subtle.digest('SHA-256', new TextEncoder().encode(saved.verifier));
    expect(authorizeUrl.searchParams.get('code_challenge')).toBe(
      Buffer.from(digest).toString('base64url'),
    );
    expect(location.href).toBe(callbackUrl());
    expect(location.assign).not.toHaveBeenCalled();
    expect(location.replace).not.toHaveBeenCalled();
  });

  it.each([
    [401, 'Could not sign in with those credentials.'],
    [429, 'Too many attempts. Please wait and try again.'],
    [503, 'Authentication is unavailable. Please try again.'],
  ])('retains the sign-in error message for HTTP %i', async (status, message) => {
    mockAuthorization();
    fetchHttp.mockResolvedValueOnce(Response.json({ message: 'Auth error' }, { status }));
    const { beginCmsOAuthSignIn } = await import('../src/lib/cms-oauth');

    await expect(beginCmsOAuthSignIn(credentials)).rejects.toThrow(message);
    expect(storage.size).toBe(0);
  });

  it.each([
    ['malformed JSON', () => new Response('invalid JSON')],
    ['missing callback URL', () => Response.json({ redirect: true })],
    [
      'unexpected callback origin',
      () => Response.json({ redirect: true, url: 'https://other.example.test/auth/callback' }),
    ],
    ['HTTP redirect', () => Response.redirect('https://other.example.test/auth/callback')],
  ])('fails closed on a sign-in response with %s', async (_name, response) => {
    mockAuthorization();
    fetchHttp.mockResolvedValueOnce(response());
    const { beginCmsOAuthSignIn } = await import('../src/lib/cms-oauth');

    await expect(beginCmsOAuthSignIn(credentials)).rejects.toThrow();
    expect(storage.size).toBe(0);
    expect(location.href).toBe(callbackUrl());
    expect(location.assign).not.toHaveBeenCalled();
    expect(location.replace).not.toHaveBeenCalled();
  });
});

describe('CMS OAuth callback', () => {
  it.each([
    { name: 'missing flow', storedFlow: null, url: callbackUrl() },
    { name: 'expired flow', storedFlow: { ...flow, expiresAt: now }, url: callbackUrl() },
    { name: 'mismatched state', storedFlow: flow, url: callbackUrl('other-state') },
    {
      name: 'mismatched issuer',
      storedFlow: flow,
      url: callbackUrl(flow.state, 'https://other.example.test'),
    },
    {
      name: 'unexpected callback path',
      storedFlow: flow,
      url: callbackUrl().replace('/auth/callback', '/other'),
    },
    {
      name: 'unexpected callback origin',
      storedFlow: flow,
      url: callbackUrl().replace(cmsOrigin, 'https://other.example.test'),
    },
  ])('rejects $name before exchanging a token', async ({ storedFlow, url }) => {
    if (storedFlow) storage.set(flowKey, JSON.stringify(storedFlow));
    location.href = url;
    const { completeCmsOAuthCallback } = await import('../src/lib/cms-oauth');

    await expect(completeCmsOAuthCallback()).rejects.toThrow(
      'This sign-in callback is invalid or expired.',
    );
    expect(fetchHttp).not.toHaveBeenCalled();
    expect(storage.has(flowKey)).toBe(false);
  });

  it.each(['user', 'editor', 'admin'])(
    'exchanges the code once and keeps the %s session in memory',
    async (role) => {
      storage.set(flowKey, JSON.stringify(flow));
      const { token, response } = tokenResponse({ role });
      fetchHttp.mockResolvedValueOnce(response);
      const { completeCmsOAuthCallback } = await import('../src/lib/cms-oauth');
      const { getCmsSession } = await import('../src/lib/cms-session');

      const exchange = completeCmsOAuthCallback();
      expect(completeCmsOAuthCallback()).toBe(exchange);
      await expect(exchange).resolves.toEqual({ role });
      expect(completeCmsOAuthCallback()).toBe(exchange);
      expect(fetchHttp).toHaveBeenCalledTimes(1);

      const request = readRequest(0);
      expect(request.url).toBe(`${authOrigin}/api/auth/oauth2/token`);
      expect(request.method).toBe('POST');
      expect(request.credentials).toBe('omit');
      expect(request.cache).toBe('no-store');
      expect(request.redirect).toBe('error');
      expect(request.headers.get('Content-Type')).toBe('application/x-www-form-urlencoded');
      expect(Object.fromEntries(new URLSearchParams(await request.text()))).toEqual({
        grant_type: 'authorization_code',
        client_id: clientId,
        code: 'test-code',
        code_verifier: flow.verifier,
        redirect_uri: callbackUri,
      });
      expect(getCmsSession()).toEqual(
        role === 'user' ? null : { role, accessToken: token, expiresAt: now + 60_000 },
      );
      expect(storage.size).toBe(0);
      expect(localStorage.setItem).not.toHaveBeenCalled();
    },
  );

  it.each([
    { name: 'unexpected issuer', overrides: { iss: 'https://other.example.test' } },
    { name: 'unexpected audience', overrides: { aud: 'urn:gootip:other' } },
    { name: 'unsupported role', overrides: { role: 'owner' } },
    { name: 'expired token', overrides: { exp: now / 1000 } },
  ])('leaves the session empty for an $name', async ({ overrides }) => {
    storage.set(flowKey, JSON.stringify(flow));
    fetchHttp.mockResolvedValueOnce(tokenResponse(overrides).response);
    const { completeCmsOAuthCallback } = await import('../src/lib/cms-oauth');
    const { getCmsSession } = await import('../src/lib/cms-session');

    await expect(completeCmsOAuthCallback()).rejects.toThrow();
    expect(getCmsSession()).toBeNull();
    expect(storage.size).toBe(0);
    expect(localStorage.setItem).not.toHaveBeenCalled();
  });
});

describe('CMS silent authorization', () => {
  const replyWithCallback = (change: (callback: URL) => void = () => {}) => {
    fetchHttp.mockImplementationOnce(async (input) => {
      const authorize = new URL(String(input));
      const callback = new URL(callbackUrl(authorize.searchParams.get('state')!));
      change(callback);
      return Response.json({ redirect: true, url: callback.href });
    });
  };

  it.each(['editor', 'admin'])(
    'recovers the %s session once without changing the URL',
    async (role) => {
      location.href = `${cmsOrigin}/categories?source=reload#items`;
      replyWithCallback();
      const { token, response } = tokenResponse({ role });
      fetchHttp.mockResolvedValueOnce(response);
      const { renewCmsSession } = await import('../src/lib/cms-oauth');
      const { getCmsSession } = await import('../src/lib/cms-session');

      const recovery = renewCmsSession();
      expect(renewCmsSession()).toBe(recovery);
      await expect(recovery).resolves.toEqual({
        status: 'authorized',
        session: { accessToken: token, expiresAt: now + 60_000, role },
      });
      expect(getCmsSession()?.accessToken).toBe(token);
      expect(fetchHttp).toHaveBeenCalledTimes(2);

      const authorize = readRequest(0);
      const params = new URL(authorize.url).searchParams;
      expect(new URL(authorize.url).pathname).toBe('/api/auth/oauth2/authorize');
      expect(authorize.method).toBe('GET');
      expect(authorize.credentials).toBe('include');
      expect(authorize.headers.get('Accept')).toBe('application/json');
      expect(Object.fromEntries(params)).toMatchObject({
        prompt: 'none',
        scope: 'openid profile',
        client_id: clientId,
        redirect_uri: callbackUri,
        resource,
        response_type: 'code',
        code_challenge_method: 'S256',
      });

      const exchange = readRequest(1);
      const form = new URLSearchParams(await exchange.text());
      expect(exchange.url).toBe(`${authOrigin}/api/auth/oauth2/token`);
      expect(exchange.credentials).toBe('omit');
      expect(Object.fromEntries(form)).toMatchObject({
        grant_type: 'authorization_code',
        code: 'test-code',
        redirect_uri: callbackUri,
        client_id: clientId,
      });
      const digest = await crypto.subtle.digest(
        'SHA-256',
        new TextEncoder().encode(form.get('code_verifier')!),
      );
      expect(params.get('code_challenge')).toBe(Buffer.from(digest).toString('base64url'));
      expect(location.href).toBe(`${cmsOrigin}/categories?source=reload#items`);
      expect(location.assign).not.toHaveBeenCalled();
      expect(location.replace).not.toHaveBeenCalled();
      expect(storage.size).toBe(0);
      expect(localStorage.setItem).not.toHaveBeenCalled();
    },
  );

  it.each([
    'login_required',
    'interaction_required',
    'consent_required',
    'account_selection_required',
  ])('requires interactive sign-in when Auth returns %s', async (error) => {
    replyWithCallback((callback) => {
      callback.searchParams.delete('code');
      callback.searchParams.set('error', error);
    });
    const { renewCmsSession } = await import('../src/lib/cms-oauth');

    await expect(renewCmsSession()).resolves.toEqual({ status: 'interaction-required' });
    expect(fetchHttp).toHaveBeenCalledTimes(1);
  });

  it.each([
    { name: 'different state', change: (url: URL) => url.searchParams.set('state', 'other-state') },
    {
      name: 'different issuer',
      change: (url: URL) => url.searchParams.set('iss', 'https://other.example.test'),
    },
    {
      name: 'different origin',
      change: (url: URL) => {
        url.hostname = 'other.example.test';
      },
    },
    {
      name: 'different path',
      change: (url: URL) => {
        url.pathname = '/other';
      },
    },
    { name: 'duplicate code', change: (url: URL) => url.searchParams.append('code', 'other-code') },
    {
      name: 'code and error',
      change: (url: URL) => url.searchParams.set('error', 'login_required'),
    },
  ])('rejects a callback with $name before token exchange', async ({ change }) => {
    replyWithCallback(change);
    const { renewCmsSession } = await import('../src/lib/cms-oauth');

    await expect(renewCmsSession()).resolves.toEqual({ status: 'invalid' });
    expect(fetchHttp).toHaveBeenCalledTimes(1);
  });

  it.each([
    { name: 'wrong issuer', claims: { iss: 'https://other.example.test' } },
    { name: 'wrong audience', claims: { aud: 'urn:gootip:core:other' } },
    { name: 'expired token', claims: { exp: now / 1000 } },
    { name: 'unsupported role', claims: { role: 'owner' } },
  ])('rejects a token with $name', async ({ claims: overrides }) => {
    replyWithCallback();
    fetchHttp.mockResolvedValueOnce(tokenResponse(overrides).response);
    const { renewCmsSession } = await import('../src/lib/cms-oauth');
    const { getCmsSession } = await import('../src/lib/cms-session');

    await expect(renewCmsSession()).resolves.toEqual({ status: 'invalid' });
    expect(getCmsSession()).toBeNull();
  });

  it('can recover from a temporary token endpoint failure on the next attempt', async () => {
    replyWithCallback();
    fetchHttp.mockResolvedValueOnce(new Response(null, { status: 503 }));
    replyWithCallback();
    fetchHttp.mockResolvedValueOnce(tokenResponse().response);
    const { renewCmsSession } = await import('../src/lib/cms-oauth');

    await expect(renewCmsSession()).resolves.toEqual({ status: 'unavailable' });
    await expect(renewCmsSession()).resolves.toMatchObject({ status: 'authorized' });
    expect(fetchHttp).toHaveBeenCalledTimes(4);
  });
});
