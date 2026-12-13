'use client';

import Link from 'next/link';

import type { SignUpCardProps } from '@/typings/components/auth/sign-up-card';
import { AuthCard } from '@/components/auth/auth-card';
import { AuthForm } from '@/components/auth/auth-form';
import { RhfTextField } from '@/components/rhf/rhf-text-field';

export const SignUpCard = (props: SignUpCardProps) => {
  const { form, onSubmit } = props;
  return (
    <AuthCard
      title="Create your account"
      description="Sign up to get started"
      footer={
        <>
          Already have an account?{' '}
          <Link
            className="font-medium text-foreground underline-offset-4 hover:underline"
            href="/login"
          >
            Sign in
          </Link>
        </>
      }
    >
      <AuthForm
        error={form.formState.errors.root?.server?.message}
        isSubmitting={form.formState.isSubmitting}
        onSubmit={onSubmit}
      >
        <RhfTextField
          autoComplete="name"
          control={form.control}
          label="Name"
          name="name"
          placeholder="Your name"
          required
          size="lg"
          type="text"
        />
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
          autoComplete="new-password"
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
