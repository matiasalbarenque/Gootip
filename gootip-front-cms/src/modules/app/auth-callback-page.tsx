import { useEffect, useState } from 'react';
import { Link } from 'react-router';

import type { AuthCallbackPageProps } from '@/typings/modules/app/auth-callback-page';
import { AuthCard } from '@/components/layout/auth-card';
import { completeCmsOAuthCallback } from '@/lib/cms-oauth';

export const AuthCallbackPage = (props: AuthCallbackPageProps) => {
  const { onComplete } = props;
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    void completeCmsOAuthCallback()
      .then(({ role, returnTo }) => {
        if (active) onComplete(role, returnTo);
      })
      .catch((caughtError: unknown) => {
        if (!active) return;
        setError(
          caughtError instanceof Error
            ? caughtError.message
            : 'Could not complete sign-in. Please try again.',
        );
      });
    return () => {
      active = false;
    };
  }, [onComplete]);

  return (
    <main className="flex min-h-screen items-center justify-center overflow-hidden p-4">
      <AuthCard
        announceChanges
        description={error ?? 'Completing your secure sign-in…'}
        title={error ? 'Sign-in failed' : 'Signing you in'}
      >
        {error && (
          <Link
            className="block text-center text-sm font-semibold text-foreground underline underline-offset-[0.2em]"
            to="/login"
          >
            Return to sign in
          </Link>
        )}
      </AuthCard>
    </main>
  );
};
