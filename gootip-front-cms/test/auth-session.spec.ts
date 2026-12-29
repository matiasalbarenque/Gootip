import { afterEach, beforeEach, expect, it, vi } from 'vitest';

const authOrigin = 'http://localhost:3000';
const cmsOrigin = 'http://cms.gootip.localhost:5173';
const resource = 'urn:gootip:core:test';
const fetchHttp = vi.fn<typeof fetch>();

beforeEach(() => {
  vi.resetModules();
  fetchHttp.mockReset();
  vi.stubEnv('VITE_AUTH_URL', authOrigin);
  vi.stubEnv('VITE_CMS_OAUTH_CLIENT_ID', 'test-cms-client');
  vi.stubEnv('VITE_CMS_OAUTH_RESOURCE', resource);
  vi.stubGlobal('fetch', fetchHttp);
  vi.stubGlobal('window', { location: { origin: cmsOrigin } });
});

afterEach(() => {
  vi.restoreAllMocks();
  vi.unstubAllEnvs();
  vi.unstubAllGlobals();
});

it('ends the Auth session with a credentialed POST', async () => {
  fetchHttp.mockResolvedValueOnce(Response.json({ success: true }));
  const { endAuthSession } = await import('../src/lib/auth-session');

  await expect(endAuthSession()).resolves.toBeUndefined();

  expect(fetchHttp).toHaveBeenCalledTimes(1);
  const [input, init] = fetchHttp.mock.calls[0];
  const request = new Request(input, init);
  expect(request.url).toBe(`${authOrigin}/api/auth/sign-out`);
  expect(request.method).toBe('POST');
  expect(request.credentials).toBe('include');
  expect(request.cache).toBe('no-store');
  expect(request.headers.get('Content-Type')).toContain('application/json');
  expect(await request.json()).toEqual({});
});

it('surfaces an Auth failure', async () => {
  fetchHttp.mockResolvedValueOnce(Response.json({ message: 'Auth error' }, { status: 503 }));
  const { endAuthSession } = await import('../src/lib/auth-session');

  await expect(endAuthSession()).rejects.toThrow('Auth could not end the session.');
});

it('uses a ten-second timeout and surfaces the abort', async () => {
  const timeout = new DOMException('The operation timed out.', 'TimeoutError');
  const createTimeout = vi
    .spyOn(AbortSignal, 'timeout')
    .mockReturnValue(AbortSignal.abort(timeout));
  fetchHttp.mockImplementationOnce(async (input, init) => {
    new Request(input, init).signal.throwIfAborted();
    throw new Error('Expected an aborted sign-out request.');
  });
  const { endAuthSession } = await import('../src/lib/auth-session');

  await expect(endAuthSession()).rejects.toMatchObject({ name: 'TimeoutError' });
  expect(createTimeout).toHaveBeenCalledWith(10_000);
});

it('clears local access on sign-out and discards a pending authorization result', async () => {
  const { endCmsSession } = await import('../src/lib/auth-session');
  const { renewCmsSession } = await import('../src/lib/cms-oauth');
  const { getCmsSession, setCmsSession } = await import('../src/lib/cms-session');
  setCmsSession({ accessToken: 'expired', expiresAt: 0, role: 'editor' });

  const exchangeStarted = Promise.withResolvers<void>();
  const tokenResponse = Promise.withResolvers<Response>();
  fetchHttp.mockImplementationOnce(async (input) => {
    const authorize = new URL(String(input));
    const callback = new URL('/auth/callback', cmsOrigin);
    callback.search = new URLSearchParams({
      code: 'test-code',
      iss: authOrigin,
      state: authorize.searchParams.get('state')!,
    }).toString();
    return Response.json({ redirect: true, url: callback.href });
  });
  fetchHttp.mockImplementationOnce(() => {
    exchangeStarted.resolve();
    return tokenResponse.promise;
  });
  fetchHttp.mockResolvedValueOnce(Response.json({ success: true }));

  const renewal = renewCmsSession();
  await exchangeStarted.promise;
  const signOut = endCmsSession();
  expect(getCmsSession()).toBeNull();
  await signOut;

  const payload = Buffer.from(
    JSON.stringify({
      aud: resource,
      exp: Math.floor(Date.now() / 1000) + 60,
      iss: authOrigin,
      role: 'editor',
    }),
  ).toString('base64url');
  tokenResponse.resolve(
    Response.json({ access_token: `header.${payload}.signature`, expires_in: 60 }),
  );
  await expect(renewal).resolves.toEqual({ status: 'invalid' });
  expect(getCmsSession()).toBeNull();
  expect(new Request(...fetchHttp.mock.calls[2]).url).toBe(`${authOrigin}/api/auth/sign-out`);
});
