import { createAuthClient } from 'better-auth/client';

import { authConfig } from './auth-config';

export const authClient = createAuthClient({
  baseURL: authConfig.authOrigin,
  disableDefaultFetchPlugins: true,
  fetchOptions: {
    cache: 'no-store',
    credentials: 'include',
    headers: { Accept: 'application/json' },
  },
});
