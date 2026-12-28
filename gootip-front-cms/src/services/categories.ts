import { z } from 'zod';

import { requestCore } from './api-client';

const categorySchema = z.object({
  id: z.uuid(),
  name: z.string(),
  description: z.string().nullable(),
  createdAt: z.iso.datetime(),
  updatedAt: z.iso.datetime(),
});

const categoryPageSchema = z.object({
  data: z.array(categorySchema),
  meta: z.object({
    page: z.int().positive(),
    limit: z.int().positive(),
    total: z.int().nonnegative(),
    totalPages: z.int().nonnegative(),
  }),
});

export type Category = z.infer<typeof categorySchema>;
export type CategoryPage = z.infer<typeof categoryPageSchema>;
export type CategorySort = {
  sortBy: 'name' | 'description';
  sortOrder: 'asc' | 'desc';
};

type CategoryInput = { name: string; description?: string | null };
type ListCategoriesOptions = Partial<CategorySort> & {
  page?: number;
  limit?: number;
  search?: string;
  signal?: AbortSignal;
};

export const listCategories = async (
  options: ListCategoriesOptions = {},
): Promise<CategoryPage> => {
  const { page = 1, limit = 20, search, signal, sortBy, sortOrder } = options;
  const query = new URLSearchParams({ page: String(page), limit: String(limit) });
  if (search?.trim()) query.set('search', search.trim());
  if (sortBy) query.set('sortBy', sortBy);
  if (sortOrder) query.set('sortOrder', sortOrder);

  const response = await requestCore(`/api/categories?${query}`, { signal });
  return categoryPageSchema.parse(await response.json());
};

export const getCategory = async (id: string, signal?: AbortSignal): Promise<Category> => {
  const response = await requestCore(`/api/categories/${encodeURIComponent(id)}`, { signal });
  return categorySchema.parse(await response.json());
};

export const createCategory = async (
  body: CategoryInput,
  signal?: AbortSignal,
): Promise<Category> => {
  const response = await requestCore('/api/categories', { method: 'POST', body, signal });
  return categorySchema.parse(await response.json());
};

export const updateCategory = async (
  id: string,
  body: Partial<CategoryInput>,
  signal?: AbortSignal,
): Promise<Category> => {
  const response = await requestCore(`/api/categories/${encodeURIComponent(id)}`, {
    method: 'PATCH',
    body,
    signal,
  });
  return categorySchema.parse(await response.json());
};
