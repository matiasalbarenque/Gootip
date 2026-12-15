type Credentials = { email: string; password: string } & (
  | { mode: 'sign-in' }
  | { mode: 'sign-up'; name: string }
);

export const submitOAuthCredentials = async (credentials: Credentials) => {
  const response = await fetch('/api/auth/email', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(credentials),
  });
  const result: { message?: string; redirect?: string } = await response.json();
  if (response.ok && result.redirect?.startsWith('/api/auth/callback?')) {
    window.location.assign(result.redirect);
    return null;
  }
  return result.message ?? 'Authentication failed. Please try again.';
};
