import { Button } from '@base-ui/react/button';
import { Input } from '@base-ui/react/input';
import { useState } from 'react';
import type { FormEvent } from 'react';

import { beginCmsOAuthSignIn } from '@/lib/cms-oauth';

type LoginPageProps = {
  notice: string | null;
};

export const LoginPage = (props: LoginPageProps) => {
  const { notice } = props;
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const handleSubmit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const formData = new FormData(event.currentTarget);
    const email = String(formData.get('email') ?? '');
    const password = String(formData.get('password') ?? '');
    setError(null);
    setIsSubmitting(true);
    try {
      const callback = await beginCmsOAuthSignIn({ email, password });
      window.location.assign(callback);
    } catch (caughtError) {
      setError(
        caughtError instanceof Error ? caughtError.message : 'Could not sign in. Please try again.',
      );
      setIsSubmitting(false);
    }
  };

  return (
    <main className="relative flex min-h-screen items-center justify-center overflow-hidden p-4">
      <div aria-hidden="true" className="login-background">
        <div className="login-wash" />
        <div className="login-blob login-blob-emerald" />
        <div className="login-blob login-blob-sky" />
        <div className="login-blob login-blob-amber" />
        <div className="login-blob login-blob-rose" />
        <div className="login-grid" />
        <div className="login-vignette" />
      </div>
      <section aria-labelledby="login-title" className="login-card">
        <header className="login-header">
          <div aria-hidden="true" className="brand-mark">
            G
          </div>
          <h1 id="login-title">Welcome back</h1>
          <p>Sign in to your account to continue</p>
        </header>
        <form aria-busy={isSubmitting} onSubmit={handleSubmit}>
          <fieldset className="login-form" disabled={isSubmitting}>
            {notice && (
              <p className="login-notice" role="status">
                {notice}
              </p>
            )}
            <label className="field-label" htmlFor="email">
              Email <span aria-hidden="true">*</span>
            </label>
            <Input
              autoComplete="email"
              className="login-input"
              id="email"
              name="email"
              placeholder="you@example.com"
              required
              type="email"
            />
            <label className="field-label" htmlFor="password">
              Password <span aria-hidden="true">*</span>
            </label>
            <Input
              autoComplete="current-password"
              className="login-input"
              id="password"
              name="password"
              placeholder="Your password"
              required
              type="password"
            />
            {error && (
              <p className="login-error" role="alert">
                {error}
              </p>
            )}
            <Button className="login-button" disabled={isSubmitting} type="submit">
              {isSubmitting ? 'Continuing…' : 'Continue'}
            </Button>
          </fieldset>
        </form>
        <p className="login-footer">Gootip content management</p>
      </section>
    </main>
  );
};
