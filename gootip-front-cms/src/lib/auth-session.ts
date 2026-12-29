import { authClient } from './auth-client';
import { revokeCmsSession } from './cms-oauth';

export const endAuthSession = async () => {
  const { error } = await authClient.signOut({
    fetchOptions: { signal: AbortSignal.timeout(10_000) },
  });
  if (error) throw new Error('Auth could not end the session.');
};

export const endCmsSession = async () => {
  const results = await Promise.allSettled([revokeCmsSession(), endAuthSession()]);
  if (results.some(({ status }) => status === 'rejected')) {
    throw new Error('Auth could not confirm that the CMS session ended.');
  }
};
