import { useEffect, useState } from 'react';

import type { CmsRole } from '@/lib/cms-session';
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
    <main className="relative flex min-h-screen items-center justify-center overflow-hidden p-4">
      <section aria-live="polite" className="login-card">
        <header className="login-header">
          <div aria-hidden="true" className="brand-mark">
            G
          </div>
          <h1>{error ? 'Sign-in failed' : 'Signing you in'}</h1>
          <p>{error ?? 'Completing your secure sign-in…'}</p>
        </header>
        {error && (
          <a className="callback-link" href="/login">
            Return to sign in
          </a>
        )}
      </section>
    </main>
  );
};
