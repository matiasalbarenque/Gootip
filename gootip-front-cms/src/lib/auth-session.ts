import { authConfig } from './auth-config';

export const endAuthSession = async () => {
  const response = await fetch(new URL('/api/auth/sign-out', authConfig.authOrigin), {
    method: 'POST',
    headers: { Accept: 'application/json', 'Content-Type': 'application/json' },
    body: '{}',
    cache: 'no-store',
    credentials: 'include',
    signal: AbortSignal.timeout(10_000),
  });
  if (!response.ok) throw new Error('Auth could not end the session.');
};
