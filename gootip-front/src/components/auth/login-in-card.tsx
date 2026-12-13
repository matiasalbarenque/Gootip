'use client';

import Link from 'next/link';

import type { LoginCardProps } from '@/typings/components/auth/login-card';
import type { CheckboxOptionProps } from '@/typings/components/rhf/rhf-checkbox';
import { AuthCard } from '@/components/auth/auth-card';
import { AuthForm } from '@/components/auth/auth-form';
import { RhfCheckbox } from '@/components/rhf/rhf-checkbox';
import { RhfTextField } from '@/components/rhf/rhf-text-field';

const options: CheckboxOptionProps[] = [
  {
    label: 'Remember me',
    value: 'remember_me',
  },
];

export const LogInCard = (props: LoginCardProps) => {
  const { form, onSubmit } = props;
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
        isLoading={form.formState.isLoading}
        isSubmitting={form.formState.isSubmitting}
        onSubmit={onSubmit}
      >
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
        <RhfCheckbox control={form.control} name="remember_me" options={options} />
      </AuthForm>
    </AuthCard>
  );
};
