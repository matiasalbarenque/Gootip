import { useState } from 'react';
import type { FormEvent } from 'react';

export const LoginPage = () => {
  const [isSubmitting, setIsSubmitting] = useState(false);

  const handleSubmit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    setIsSubmitting(true);
  };

  return (
    <main className="relative flex min-h-screen items-center justify-center overflow-hidden p-4">
      <div aria-hidden="true" className="login-background">
        <div className="login-wash" />
        <div className="login-blob login-blob-emerald" />
        <div className="login-blob login-blob-sky" />
        <div className="login-blob login-blob-amber" />
        <div className="login-grid" />
        <div className="login-vignette" />
      </div>
      <section aria-labelledby="login-title" className="login-card">
        <header className="login-header">
          <div aria-hidden="true" className="brand-mark">G</div>
          <h1 id="login-title">Welcome back</h1>
          <p>Sign in to your account to continue</p>
        </header>
        <form aria-busy={isSubmitting} className="login-form" onSubmit={handleSubmit}>
          <label className="field-label" htmlFor="email">Email</label>
          <input
            autoComplete="email"
            className="login-input"
            id="email"
            name="email"
            placeholder="you@example.com"
            required
            type="email"
          />
          <label className="field-label" htmlFor="password">Password</label>
          <input
            autoComplete="current-password"
            className="login-input"
            id="password"
            name="password"
            placeholder="Your password"
            required
            type="password"
          />
          <button className="login-button" disabled={isSubmitting} type="submit">
            {isSubmitting ? 'Continuing…' : 'Continue'}
          </button>
        </form>
        <p className="login-footer">Gootip content management</p>
      </section>
    </main>
  );
};
