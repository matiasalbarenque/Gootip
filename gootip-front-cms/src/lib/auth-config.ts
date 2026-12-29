import { z } from 'zod';

const originSchema = z.url().refine((value) => {
  const url = new URL(value);
  return url.origin === value && !url.search && !url.hash;
}, 'Auth URL must be an origin without a path.');

const configSchema = z.object({
  authOrigin: originSchema.default('http://localhost:3000'),
  clientId: z.string().trim().default(''),
  refreshEnabled: z
    .enum(['true', 'false'])
    .default('false')
    .transform((value) => value === 'true'),
  resource: z.string().trim().min(1).default('urn:gootip:core:local'),
});

export const authConfig = configSchema.parse({
  authOrigin: import.meta.env.VITE_AUTH_URL,
  clientId: import.meta.env.VITE_CMS_OAUTH_CLIENT_ID,
  refreshEnabled: import.meta.env.VITE_CMS_OAUTH_REFRESH_ENABLED,
  resource: import.meta.env.VITE_CMS_OAUTH_RESOURCE,
});
