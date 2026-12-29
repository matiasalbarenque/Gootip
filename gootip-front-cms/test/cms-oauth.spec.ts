import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

const cmsOrigin = 'http://cms.gootip.localhost:5173';
const authOrigin = 'http://localhost:3000';
const callbackUri = `${cmsOrigin}/auth/callback`;
const clientId = 'test-cms-client';
const resource = 'urn:gootip:core:test';
const flowKey = 'gootip-cms-oauth-flow';
const expiryKey = 'gootip-cms-session-expiry';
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
  vi.stubEnv('VITE_CMS_OAUTH_REFRESH_ENABLED', 'false');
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

const tokenResponse = (overrides: Partial<typeof claims> = {}, refreshToken?: string) => {
  const payload = Buffer.from(JSON.stringify({ ...claims, ...overrides })).toString('base64url');
  const token = `header.${payload}.signature`;
  return {
    token,
    response: Response.json({ access_token: token, expires_in: 60, refresh_token: refreshToken }),
  };
};

describe('CMS OAuth sign-in', () => {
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

describe('CMS token refresh', () => {
  beforeEach(() => {
    vi.stubEnv('VITE_CMS_OAUTH_REFRESH_ENABLED', 'true');
  });

  it('requests offline access and keeps the refresh token in memory', async () => {
    const authorization = mockAuthorization();
    fetchHttp.mockImplementationOnce(async () => Response.json({ url: authorization.callback() }));
    const { token, response } = tokenResponse({}, 'first-refresh');
    fetchHttp.mockResolvedValueOnce(response);
    const { beginCmsOAuthSignIn, completeCmsOAuthCallback } = await import('../src/lib/cms-oauth');
    const { getCmsSession } = await import('../src/lib/cms-session');

    location.href = cmsOrigin + (await beginCmsOAuthSignIn(credentials));
    expect(new URL(readRequest(0).url).searchParams.get('scope')).toBe(
      'openid profile offline_access',
    );
    await completeCmsOAuthCallback();

    expect(getCmsSession()).toMatchObject({ accessToken: token, refreshToken: 'first-refresh' });
    expect([...storage.entries()]).toEqual([[expiryKey, String(now + 60_000)]]);
    expect(localStorage.setItem).not.toHaveBeenCalled();
  });

  it('shares a single refresh across callers and uses the rotated token when needed', async () => {
    const { setCmsSession } = await import('../src/lib/cms-session');
    const { getValidCmsSession } = await import('../src/lib/cms-oauth');
    setCmsSession({
      role: 'editor',
      accessToken: 'expired',
      expiresAt: now,
      refreshToken: 'first',
    });
    const replacement = tokenResponse({}, 'second');
    fetchHttp.mockResolvedValueOnce(replacement.response);

    const sessions = await Promise.all([getValidCmsSession(), getValidCmsSession()]);

    expect(fetchHttp).toHaveBeenCalledTimes(1);
    expect(sessions[0]).toBe(sessions[1]);
    expect(sessions[0]).toMatchObject({ accessToken: replacement.token, refreshToken: 'second' });
    const request = readRequest(0);
    expect(request.url).toBe(authOrigin + '/api/auth/oauth2/token');
    expect(request.credentials).toBe('omit');
    expect(Object.fromEntries(new URLSearchParams(await request.text()))).toEqual({
      client_id: clientId,
      grant_type: 'refresh_token',
      refresh_token: 'first',
      resource,
    });

    vi.mocked(Date.now).mockReturnValue(now + 61_000);
    fetchHttp.mockResolvedValueOnce(tokenResponse({}, 'third').response);
    await expect(getValidCmsSession()).resolves.toMatchObject({ refreshToken: 'third' });
    expect(new URLSearchParams(await readRequest(1).text()).get('refresh_token')).toBe('second');
  });

  it('does not retry a rejected grant or send a Core write after rejection', async () => {
    vi.stubEnv('VITE_CORE_URL', 'https://core.example.test');
    const { setCmsSession } = await import('../src/lib/cms-session');
    const { requestCore } = await import('../src/services/api-client');
    setCmsSession({
      role: 'editor',
      accessToken: 'expired',
      expiresAt: now,
      refreshToken: 'first',
    });
    fetchHttp.mockResolvedValueOnce(Response.json({ error: 'invalid_grant' }, { status: 400 }));

    await expect(requestCore('/categories', { method: 'POST' })).rejects.toThrow(
      'Your session expired',
    );
    await expect(requestCore('/categories', { method: 'POST' })).rejects.toThrow(
      'Your session expired',
    );
    expect(fetchHttp).toHaveBeenCalledTimes(1);
  });

  it('revokes the replacement token when sign-out overlaps an in-flight refresh', async () => {
    const { getCmsSession, setCmsSession } = await import('../src/lib/cms-session');
    const { getValidCmsSession, revokeCmsSession } = await import('../src/lib/cms-oauth');
    setCmsSession({
      role: 'editor',
      accessToken: 'expired',
      expiresAt: now,
      refreshToken: 'first',
    });
    const response = Promise.withResolvers<Response>();
    fetchHttp.mockReturnValueOnce(response.promise).mockResolvedValueOnce(new Response(null));

    const refreshing = getValidCmsSession();
    const signingOut = revokeCmsSession();
    expect(getCmsSession()).toBeNull();
    response.resolve(tokenResponse({}, 'replacement').response);

    await expect(refreshing).resolves.toBeNull();
    await signingOut;
    expect(getCmsSession()).toBeNull();
    expect(storage.size).toBe(0);
    const revoke = readRequest(1);
    expect(revoke.url).toBe(authOrigin + '/api/auth/oauth2/revoke');
    expect(Object.fromEntries(new URLSearchParams(await revoke.text()))).toEqual({
      client_id: clientId,
      token: 'replacement',
      token_type_hint: 'refresh_token',
    });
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
      expect(getCmsSession()).toEqual({ role, accessToken: token, expiresAt: now + 60_000 });
      expect(storage.has(flowKey)).toBe(false);
      expect(storage.get(expiryKey)).toBe(role === 'user' ? undefined : String(now + 60_000));
      expect([...storage.values()]).not.toContain(token);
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

describe('CMS session restoration', () => {
  const returnTo = '/categories/edit?source=categories#details';
  const expiresAt = now + 30_000;

  it('starts a non-interactive PKCE flow and saves the current route and deadline', async () => {
    location.href = cmsOrigin + returnTo;
    storage.set(expiryKey, String(expiresAt));
    const { beginCmsSessionRestore } = await import('../src/lib/cms-oauth');

    await expect(beginCmsSessionRestore()).resolves.toBe(true);

    const authorizeUrl = new URL(String(location.replace.mock.calls[0][0]));
    expect(authorizeUrl.origin + authorizeUrl.pathname).toBe(
      `${authOrigin}/api/auth/oauth2/authorize`,
    );
    expect(Object.fromEntries(authorizeUrl.searchParams)).toMatchObject({
      prompt: 'none',
      client_id: clientId,
      redirect_uri: callbackUri,
      code_challenge_method: 'S256',
    });
    expect(JSON.parse(storage.get(flowKey)!)).toMatchObject({
      state: authorizeUrl.searchParams.get('state'),
      restore: { returnTo, expiresAt },
    });
    expect(storage.has(expiryKey)).toBe(false);
  });

  it('exchanges the restoration code without extending the CMS session', async () => {
    storage.set(flowKey, JSON.stringify({ ...flow, restore: { returnTo, expiresAt } }));
    const { token, response } = tokenResponse();
    fetchHttp.mockResolvedValueOnce(response);
    const { completeCmsOAuthCallback } = await import('../src/lib/cms-oauth');
    const { getCmsSession } = await import('../src/lib/cms-session');

    await expect(completeCmsOAuthCallback()).resolves.toEqual({ role: 'editor', returnTo });
    expect(getCmsSession()).toEqual({ role: 'editor', accessToken: token, expiresAt });
    expect([...storage.entries()]).toEqual([[expiryKey, String(expiresAt)]]);
  });

  it('returns to sign-in when the Auth cookie session has ended', async () => {
    storage.set(flowKey, JSON.stringify({ ...flow, restore: { returnTo, expiresAt } }));
    location.href = `${callbackUri}?${new URLSearchParams({
      state: flow.state,
      iss: authOrigin,
      error: 'login_required',
    })}`;
    const { completeCmsOAuthCallback } = await import('../src/lib/cms-oauth');

    await expect(completeCmsOAuthCallback()).resolves.toEqual({ role: null });
    expect(fetchHttp).not.toHaveBeenCalled();
    expect(storage.size).toBe(0);
  });

  it.each(['expired', 'signed out'])('skips restoration for a %s session', async (status) => {
    location.href = cmsOrigin + returnTo;
    storage.set(expiryKey, String(status === 'expired' ? now : expiresAt));
    const { clearCmsSession } = await import('../src/lib/cms-session');
    const { beginCmsSessionRestore } = await import('../src/lib/cms-oauth');
    if (status === 'signed out') clearCmsSession();

    await expect(beginCmsSessionRestore()).resolves.toBe(false);
    expect(location.replace).not.toHaveBeenCalled();
    expect(storage.size).toBe(0);
  });
});
