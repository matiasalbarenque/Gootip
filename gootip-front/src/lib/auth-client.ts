import { createAuthClient } from 'better-auth/react';

import { ENV } from '@/constants/env';

export const authClient = createAuthClient({
  baseURL: ENV.NEXT_PUBLIC_BETTER_AUTH_URL,
  fetchOptions: { credentials: 'omit' },
});

type EmailCredentials = { email: string; password: string } & (
  | { mode: 'sign-in'; remember_me: boolean }
  | { mode: 'sign-up'; name: string }
);

export const authenticateWithEmail = async (credentials: EmailCredentials) => {
  const { email, password } = credentials;
  let sessionToken: string | null = null;
  const fetchOptions = {
    onSuccess: ({ response }: { response: Response }) => {
      sessionToken = response.headers.get('set-auth-token');
    },
  };

  const result =
    credentials.mode === 'sign-up'
      ? await authClient.signUp.email({ email, password, name: credentials.name }, fetchOptions)
      : await authClient.signIn.email(
          { email, password, rememberMe: credentials.remember_me },
          fetchOptions,
        );

  if (result.error) {
    return { error: result.error.message || 'Authentication failed. Please try again.' };
  }

  if (!sessionToken || !result.data?.user) {
    return { error: 'Could not start your session. Please try again.' };
  }

  const { data } = await authClient.$fetch<{ token: string }>('/token', {
    method: 'GET',
    headers: { Authorization: `Bearer ${sessionToken}` },
  });

  if (typeof data?.token !== 'string' || !data.token) {
    return { error: 'Could not start your session. Please try again.' };
  }

  return {
    session: {
      accessToken: data.token,
      userId: result.data.user.id,
      email: result.data.user.email,
    },
  };
};
