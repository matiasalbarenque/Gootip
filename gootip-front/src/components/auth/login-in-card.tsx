'use client';

import Link from 'next/link';

import type { LoginCardProps } from '@/typings/components/auth/login-card';
import { AuthCard } from '@/components/auth/auth-card';
import { AuthForm } from '@/components/auth/auth-form';
import { RhfTextField } from '@/components/rhf/rhf-text-field';
import { useAuthStore } from '@/stores/auth.store';

export const LogInCard = (props: LoginCardProps) => {
  const { accessDenied, form, onSubmit, sessionExpired, signOutFailed } = props;
  const authStore = useAuthStore();
  return (
    <AuthCard
      title="Welcome back"
      description="Sign in to your account to continue"
      footer={
        <>
          No account?{' '}
          <Link
            className="font-medium text-foreground underline-offset-4 hover:underline"
            href="/signup"
          >
            Sign up
          </Link>
        </>
      }
    >
      <AuthForm
        error={form.formState.errors.root?.server?.message}
        isSubmitting={form.formState.isSubmitting}
        onSubmit={onSubmit}
      >
        {accessDenied && (
          <p className="text-sm text-destructive" role="alert">
            Access denied. Use a customer account to sign in to the storefront.
          </p>
        )}
        {!accessDenied && (sessionExpired || authStore.sessionExpired) && (
          <p className="text-sm text-destructive" role="status">
            Session expired
          </p>
        )}
        {signOutFailed && (
          <p className="text-sm text-amber-800" role="status">
            Your storefront session ended, but Gootip Auth could not confirm refresh-token
            revocation.
          </p>
        )}
        <RhfTextField
          autoComplete="email"
          control={form.control}
          label="Email"
          name="email"
          placeholder="you@example.com"
          required
          size="lg"
          type="email"
        />
        <RhfTextField
          autoComplete="current-password"
          control={form.control}
          label="Password"
          name="password"
          placeholder="Your password"
          required
          size="lg"
          type="password"
        />
      </AuthForm>
    </AuthCard>
  );
};
