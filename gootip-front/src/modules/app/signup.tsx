'use client';

import { useForm } from 'react-hook-form';

import type { SignUpFormValues } from '@/typings/modules/sign-up';
import { SignUpCard } from '@/components/auth/sign-up-card';
import { authenticateWithEmail } from '@/lib/auth-client';
import { submitOAuthCredentials } from '@/lib/storefront-auth-client';
import { useAuthStore } from '@/stores/auth.store';

export const SignUpPageModule = (props: { oauthEnabled: boolean }) => {
  const { oauthEnabled } = props;
  const authStore = useAuthStore();
  const form = useForm<SignUpFormValues>({
    defaultValues: { name: '', email: '', password: '' },
  });

  const submit = form.handleSubmit(async (props) => {
    const { name, email, password } = props;
    try {
      const credentials = {
        mode: 'sign-up' as const,
        email,
        name: name.trim(),
        password,
      };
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
      form.setError('root.server', { message: 'Could not create your account. Please try again.' });
    }
  });

  return <SignUpCard form={form} onSubmit={submit} />;
};
