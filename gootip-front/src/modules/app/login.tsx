'use client';

import { useForm } from 'react-hook-form';

import type { LoginFormValues } from '@/typings/modules/log-in';
import { LogInCard } from '@/components/auth/login-in-card';
import { authenticateWithEmail } from '@/lib/auth-client';
import { submitOAuthCredentials } from '@/lib/storefront-auth-client';
import { useAuthStore } from '@/stores/auth.store';

export const LoginPageModule = (props: {
  accessDenied: boolean;
  oauthEnabled: boolean;
  sessionExpired: boolean;
  signOutFailed: boolean;
}) => {
  const { accessDenied, oauthEnabled, sessionExpired, signOutFailed } = props;
  const authStore = useAuthStore();

  const form = useForm<LoginFormValues>({
    defaultValues: { email: '', password: '' },
  });

  const submitHandler = form.handleSubmit(async (props) => {
    const { email, password } = props;

    try {
      const credentials = { mode: 'sign-in' as const, email, password };
      if (oauthEnabled) {
        const error = await submitOAuthCredentials(credentials);
        if (error) form.setError('root.server', { message: error });
        return;
      }
      const result = await authenticateWithEmail(credentials);

      if (!result.session) {
        form.setError('root.server', { message: result.error });
        return;
      }

      form.resetField('password');
      authStore.setSession(result.session);
    } catch {
      form.setError('root.server', { message: 'Could not sign in. Please try again.' });
    }
  });

  return (
    <LogInCard
      accessDenied={accessDenied}
      form={form}
      onSubmit={submitHandler}
      sessionExpired={sessionExpired}
      signOutFailed={signOutFailed}
    />
  );
};
