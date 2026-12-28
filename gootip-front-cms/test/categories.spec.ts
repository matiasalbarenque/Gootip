import { afterEach, beforeEach, expect, it, vi } from 'vitest';

import { clearCmsSession, setCmsSession } from '../src/lib/cms-session';
import {
  createCategory,
  getCategory,
  listCategories,
  updateCategory,
} from '../src/services/categories';

const category = {
  id: '00509685-06bf-4260-97c7-e3687df92fc4',
  name: 'Beverages',
  description: null,
  createdAt: '2026-12-27T12:00:00.000Z',
  updatedAt: '2026-12-27T12:00:00.000Z',
};
const coreOrigin = 'http://core.gootip.localhost:3005';
const fetchHttp = vi.fn<typeof fetch>();

beforeEach(() => {
  fetchHttp.mockReset();
  vi.stubGlobal('fetch', fetchHttp);
  vi.stubEnv('VITE_CORE_URL', coreOrigin);
});

afterEach(() => {
  clearCmsSession();
  vi.unstubAllEnvs();
  vi.unstubAllGlobals();
});

it('calls the configured Core URL directly in development', async () => {
  vi.stubEnv('DEV', true);
  fetchHttp.mockResolvedValueOnce(Response.json(category));

  await expect(getCategory(category.id)).resolves.toEqual(category);
  expect(fetchHttp.mock.calls[0][0]).toBe(`${coreOrigin}/api/categories/${category.id}`);
});

it('requires a Core URL before making a request', async () => {
  vi.stubEnv('VITE_CORE_URL', '');

  await expect(listCategories()).rejects.toThrow('VITE_CORE_URL must be configured.');
  expect(fetchHttp).not.toHaveBeenCalled();
});

it('sends category sorting with server-side pagination', async () => {
  fetchHttp.mockResolvedValueOnce(
    Response.json({ data: [], meta: { page: 2, limit: 10, total: 0, totalPages: 0 } }),
  );

  await listCategories({ page: 2, limit: 10, sortBy: 'description', sortOrder: 'desc' });

  const [input] = fetchHttp.mock.calls[0];
  expect(input).toBe(
    `${coreOrigin}/api/categories?page=2&limit=10&sortBy=description&sortOrder=desc`,
  );
});

it('reads paginated categories and detail without sending a bearer token', async () => {
  setCmsSession({
    accessToken: 'test-access-token',
    expiresAt: Date.now() + 60_000,
    role: 'editor',
  });
  const page = { data: [category], meta: { page: 2, limit: 1, total: 2, totalPages: 2 } };
  fetchHttp
    .mockResolvedValueOnce(Response.json(page))
    .mockResolvedValueOnce(Response.json(category));

  await expect(listCategories({ page: 2, limit: 1, search: ' A & B ' })).resolves.toEqual(page);
  await expect(getCategory(category.id)).resolves.toEqual(category);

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
  setCmsSession({ accessToken: 'test-create-token', expiresAt, role: 'editor' });
  const renamed = { ...category, name: 'Drinks' };
  fetchHttp
    .mockResolvedValueOnce(Response.json(category, { status: 201 }))
    .mockResolvedValueOnce(Response.json(renamed));

  await expect(createCategory({ name: category.name })).resolves.toEqual(category);
  setCmsSession({ accessToken: 'test-update-token', expiresAt, role: 'editor' });
  await expect(updateCategory(category.id, { name: renamed.name })).resolves.toEqual(renamed);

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

it('rejects an expired write locally and surfaces a duplicate name from Core', async () => {
  setCmsSession({ accessToken: 'test-expired-token', expiresAt: 0, role: 'editor' });
  await expect(createCategory({ name: category.name })).rejects.toThrow('Your session expired.');
  expect(fetchHttp).not.toHaveBeenCalled();

  setCmsSession({
    accessToken: 'test-access-token',
    expiresAt: Date.now() + 60_000,
    role: 'editor',
  });
  fetchHttp.mockResolvedValueOnce(
    Response.json({ message: 'A category with this name already exists' }, { status: 409 }),
  );
  await expect(createCategory({ name: category.name })).rejects.toThrow(
    'A category with this name already exists',
  );
});
