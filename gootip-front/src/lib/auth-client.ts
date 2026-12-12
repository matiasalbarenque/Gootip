import { createAuthClient } from 'better-auth/react';

import { ENV } from '@/constants/env';

export const authClient = createAuthClient({
  baseURL: ENV.NEXT_PUBLIC_BETTER_AUTH_URL,
});
