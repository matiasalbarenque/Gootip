import { afterEach, beforeEach, expect, it, vi } from 'vitest';

const authOrigin = 'http://localhost:3000';
const fetchHttp = vi.fn<typeof fetch>();

beforeEach(() => {
  vi.resetModules();
  fetchHttp.mockReset();
  vi.stubEnv('VITE_AUTH_URL', authOrigin);
  vi.stubGlobal('fetch', fetchHttp);
  vi.stubGlobal('window', { location: { origin: 'http://cms.gootip.localhost:5173' } });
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
