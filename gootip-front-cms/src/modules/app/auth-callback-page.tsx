import { useEffect, useState } from 'react';

import type { CmsRole } from '@/lib/cms-session';
import { AuthCard } from '@/components/layout/auth-card';
import { completeCmsOAuthCallback } from '@/lib/cms-oauth';

type AuthCallbackPageProps = {
  onComplete: (role: CmsRole) => void;
};

export const AuthCallbackPage = (props: AuthCallbackPageProps) => {
  const { onComplete } = props;
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    void completeCmsOAuthCallback()
      .then(({ role }) => {
        if (active) onComplete(role);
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
          <a
            className="block text-center text-sm font-semibold text-foreground underline underline-offset-[0.2em]"
            href="/login"
          >
            Return to sign in
          </a>
        )}
      </AuthCard>
    </main>
  );
};
