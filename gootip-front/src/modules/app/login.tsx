'use client';

import { useForm } from 'react-hook-form';

import type { LoginFormValues } from '@/typings/modules/log-in';
import { LogInCard } from '@/components/auth/login-in-card';
import { authenticateWithEmail } from '@/lib/auth-client';
import { useAuthStore } from '@/stores/auth.store';
import { useSessionStore } from '@/stores/session.store';

export const LoginPageModule = () => {
  const sessionStore = useSessionStore();
  const authStore = useAuthStore();

  const form = useForm<LoginFormValues>({
    defaultValues: async () => {
      const email = useSessionStore.getState().email ?? '';
      return { email, password: '', remember_me: [] };
    },
  });

  const submitHandler = form.handleSubmit(async (props) => {
    const { email, password, remember_me } = props;
    const rememberMe = remember_me.length > 0;

    try {
      const result = await authenticateWithEmail({
        mode: 'sign-in',
        email,
        password,
        remember_me: rememberMe,
      });

      if (!result.session) {
        form.setError('root.server', { message: result.error });
        return;
      }

      sessionStore.setEmail(rememberMe ? result.session.email : undefined);
      form.resetField('password');
      authStore.setSession(result.session);
    } catch {
      form.setError('root.server', { message: 'Could not sign in. Please try again.' });
    }
  });

  return <LogInCard form={form} onSubmit={submitHandler} />;
};
