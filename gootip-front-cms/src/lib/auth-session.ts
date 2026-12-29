import { authClient } from './auth-client';
import { invalidateCmsAuthorization } from './cms-oauth';
import { clearCmsSession } from './cms-session';

export const endAuthSession = async () => {
  const { error } = await authClient.signOut({
    fetchOptions: { signal: AbortSignal.timeout(10_000) },
  });
  if (error) throw new Error('Auth could not end the session.');
};

export const endCmsSession = async () => {
  invalidateCmsAuthorization();
  clearCmsSession();
  await endAuthSession();
};
