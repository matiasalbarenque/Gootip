import { authClient } from './auth-client';

export const endAuthSession = async () => {
  const { error } = await authClient.signOut({
    fetchOptions: { signal: AbortSignal.timeout(10_000) },
  });
  if (error) throw new Error('Auth could not end the session.');
};
