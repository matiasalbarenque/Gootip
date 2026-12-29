import { afterEach, beforeEach, expect, it, vi } from 'vitest';

let categories: typeof import('../src/services/categories');
let cmsSession: typeof import('../src/lib/cms-session');

const category = {
  id: '00509685-06bf-4260-97c7-e3687df92fc4',
  name: 'Beverages',
  description: null,
  createdAt: '2026-12-27T12:00:00.000Z',
  updatedAt: '2026-12-27T12:00:00.000Z',
};
const cmsOrigin = 'http://cms.gootip.localhost:5173';
const authOrigin = 'http://auth.gootip.localhost:3000';
const resource = 'urn:gootip:core:test';
const coreOrigin = 'http://core.gootip.localhost:3005';
const fetchHttp = vi.fn<typeof fetch>();

beforeEach(async () => {
  vi.resetModules();
  fetchHttp.mockReset();
  vi.stubGlobal('fetch', fetchHttp);
  vi.stubEnv('VITE_CORE_URL', coreOrigin);
  vi.stubEnv('VITE_AUTH_URL', authOrigin);
  vi.stubEnv('VITE_CMS_OAUTH_CLIENT_ID', 'test-cms-client');
  vi.stubEnv('VITE_CMS_OAUTH_RESOURCE', resource);
  vi.stubGlobal('window', { location: { origin: cmsOrigin } });
  categories = await import('../src/services/categories');
  cmsSession = await import('../src/lib/cms-session');
});

afterEach(() => {
  cmsSession.clearCmsSession();
  vi.unstubAllEnvs();
  vi.unstubAllGlobals();
});

it('calls the configured Core URL directly in development', async () => {
  vi.stubEnv('DEV', true);
  fetchHttp.mockResolvedValueOnce(Response.json(category));

  await expect(categories.getCategory(category.id)).resolves.toEqual(category);
  expect(fetchHttp.mock.calls[0][0]).toBe(`${coreOrigin}/api/categories/${category.id}`);
});

it('requires a Core URL before making a request', async () => {
  vi.stubEnv('VITE_CORE_URL', '');

  await expect(categories.listCategories()).rejects.toThrow('VITE_CORE_URL must be configured.');
  expect(fetchHttp).not.toHaveBeenCalled();
});

it('sends category sorting with server-side pagination', async () => {
  fetchHttp.mockResolvedValueOnce(
    Response.json({ data: [], meta: { page: 2, limit: 10, total: 0, totalPages: 0 } }),
  );

  await categories.listCategories({ page: 2, limit: 10, sortBy: 'description', sortOrder: 'desc' });

  const [input] = fetchHttp.mock.calls[0];
  expect(input).toBe(
    `${coreOrigin}/api/categories?page=2&limit=10&sortBy=description&sortOrder=desc`,
  );
});

it('reads paginated categories and detail without sending a bearer token', async () => {
  cmsSession.setCmsSession({
    accessToken: 'test-access-token',
    expiresAt: Date.now() + 60_000,
    role: 'editor',
  });
  const page = { data: [category], meta: { page: 2, limit: 1, total: 2, totalPages: 2 } };
  fetchHttp
    .mockResolvedValueOnce(Response.json(page))
    .mockResolvedValueOnce(Response.json(category));

  await expect(
    categories.listCategories({ page: 2, limit: 1, search: ' A & B ' }),
  ).resolves.toEqual(page);
  await expect(categories.getCategory(category.id)).resolves.toEqual(category);

  const [listInput, listInit] = fetchHttp.mock.calls[0];
  const listRequest = new Request(listInput, listInit);
  expect(listRequest.url).toBe(`${coreOrigin}/api/categories?page=2&limit=1&search=A+%26+B`);
  expect(listRequest.headers.has('Authorization')).toBe(false);
  expect(listRequest.credentials).toBe('omit');
  expect(listRequest.cache).toBe('no-store');
  const detailRequest = new Request(...fetchHttp.mock.calls[1]);
  expect(detailRequest.url).toBe(`${coreOrigin}/api/categories/${category.id}`);
  expect(detailRequest.headers.has('Authorization')).toBe(false);
});

it('uses the current session for POST and PATCH JSON requests', async () => {
  const expiresAt = Date.now() + 60_000;
  cmsSession.setCmsSession({ accessToken: 'test-create-token', expiresAt, role: 'editor' });
  const renamed = { ...category, name: 'Drinks' };
  fetchHttp
    .mockResolvedValueOnce(Response.json(category, { status: 201 }))
    .mockResolvedValueOnce(Response.json(renamed));

  await expect(categories.createCategory({ name: category.name })).resolves.toEqual(category);
  cmsSession.setCmsSession({ accessToken: 'test-update-token', expiresAt, role: 'editor' });
  await expect(categories.updateCategory(category.id, { name: renamed.name })).resolves.toEqual(
    renamed,
  );

  const createRequest = new Request(...fetchHttp.mock.calls[0]);
  expect(createRequest.url).toBe(`${coreOrigin}/api/categories`);
  expect(createRequest.method).toBe('POST');
  expect(createRequest.headers.get('Authorization')).toBe('Bearer test-create-token');
  expect(createRequest.headers.get('Content-Type')).toBe('application/json');
  expect(await createRequest.json()).toEqual({ name: category.name });

  const updateRequest = new Request(...fetchHttp.mock.calls[1]);
  expect(updateRequest.url).toBe(`${coreOrigin}/api/categories/${category.id}`);
  expect(updateRequest.method).toBe('PATCH');
  expect(updateRequest.headers.get('Authorization')).toBe('Bearer test-update-token');
  expect(await updateRequest.json()).toEqual({ name: renamed.name });
});

it('rejects a signed-out write locally and surfaces a duplicate name from Core', async () => {
  await expect(categories.createCategory({ name: category.name })).rejects.toThrow(
    'Your session expired.',
  );
  expect(fetchHttp).not.toHaveBeenCalled();

  cmsSession.setCmsSession({
    accessToken: 'test-access-token',
    expiresAt: Date.now() + 60_000,
    role: 'editor',
  });
  fetchHttp.mockResolvedValueOnce(
    Response.json({ message: 'A category with this name already exists' }, { status: 409 }),
  );
  await expect(categories.createCategory({ name: category.name })).rejects.toThrow(
    'A category with this name already exists',
  );
});

const mockSilentCallback = (error?: string) => {
  fetchHttp.mockImplementationOnce(async (input) => {
    const authorize = new URL(String(input));
    const callback = new URL('/auth/callback', cmsOrigin);
    callback.search = new URLSearchParams({
      state: authorize.searchParams.get('state')!,
      iss: authOrigin,
      ...(error ? { error } : { code: 'test-code' }),
    }).toString();
    return Response.json({ redirect: true, url: callback.href });
  });
};

const coreTokenResponse = (role: 'editor' | 'user') => {
  const claims = Buffer.from(
    JSON.stringify({
      aud: resource,
      exp: Math.floor(Date.now() / 1000) + 60,
      iss: authOrigin,
      role,
    }),
  ).toString('base64url');
  const token = `header.${claims}.signature`;
  return { token, response: Response.json({ access_token: token, expires_in: 60 }) };
};

it('shares renewal between the expiry check and concurrent writes to Core', async () => {
  cmsSession.setCmsSession({ accessToken: 'expired', expiresAt: 0, role: 'editor' });
  const { getCmsSessionForRequest } = await import('../src/lib/cms-oauth');
  const exchangeStarted = Promise.withResolvers<void>();
  const exchange = Promise.withResolvers<Response>();
  mockSilentCallback();
  fetchHttp.mockImplementationOnce(() => {
    exchangeStarted.resolve();
    return exchange.promise;
  });
  fetchHttp
    .mockResolvedValueOnce(Response.json(category))
    .mockResolvedValueOnce(Response.json(category));

  const expiryCheck = getCmsSessionForRequest();
  const create = categories.createCategory({ name: category.name });
  const update = categories.updateCategory(category.id, { name: category.name });
  await exchangeStarted.promise;
  expect(fetchHttp).toHaveBeenCalledTimes(2);

  const { token, response } = coreTokenResponse('editor');
  exchange.resolve(response);
  await Promise.all([expiryCheck, create, update]);

  const writes = fetchHttp.mock.calls.slice(2).map((call) => new Request(...call));
  expect(writes.map((request) => request.method)).toEqual(['POST', 'PATCH']);
  expect(writes.map((request) => request.headers.get('Authorization'))).toEqual([
    `Bearer ${token}`,
    `Bearer ${token}`,
  ]);
});

it('withholds the mutation during an Auth outage and does not replay a sent write', async () => {
  cmsSession.setCmsSession({ accessToken: 'expired', expiresAt: 0, role: 'editor' });
  fetchHttp.mockResolvedValueOnce(new Response(null, { status: 503 }));
  await expect(categories.createCategory({ name: category.name })).rejects.toThrow(
    'Auth is unavailable',
  );
  expect(fetchHttp).toHaveBeenCalledTimes(1);

  mockSilentCallback();
  fetchHttp.mockResolvedValueOnce(coreTokenResponse('editor').response);
  fetchHttp.mockRejectedValueOnce(new TypeError('Connection lost'));
  await expect(categories.createCategory({ name: category.name })).rejects.toThrow(
    'Connection lost',
  );
  expect(fetchHttp).toHaveBeenCalledTimes(4);
  expect(new Request(...fetchHttp.mock.calls[3]).url).toBe(`${coreOrigin}/api/categories`);
});

it.each(['missing Auth session', 'ineligible role'])(
  'blocks Core writes after renewal reports %s',
  async (reason) => {
    cmsSession.setCmsSession({ accessToken: 'expired', expiresAt: 0, role: 'editor' });
    const missing = reason === 'missing Auth session';
    mockSilentCallback(missing ? 'login_required' : undefined);
    if (!missing) fetchHttp.mockResolvedValueOnce(coreTokenResponse('user').response);

    await expect(categories.createCategory({ name: category.name })).rejects.toThrow(
      'Your session expired',
    );
    expect(fetchHttp).toHaveBeenCalledTimes(missing ? 1 : 2);
    expect(cmsSession.getCmsSession()).toBeNull();
  },
);
