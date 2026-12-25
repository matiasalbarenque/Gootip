import { useCallback, useState } from 'react';

import type { CmsRole } from '@/lib/cms-session';

import { AuthCallbackPage } from './auth-callback-page';
import { LoginPage } from './login-page';

export const App = () => {
  const [signedInRole, setSignedInRole] = useState<CmsRole | null>(null);
  const handleComplete = useCallback((role: CmsRole) => setSignedInRole(role), []);

  if (signedInRole) {
    return (
      <main className="signed-in-placeholder">
        <h1>Sign-in complete</h1>
        <p>Authenticated with the {signedInRole} role.</p>
      </main>
    );
  }

  if (window.location.pathname === '/auth/callback') {
    return <AuthCallbackPage onComplete={handleComplete} />;
  }

  return <LoginPage />;
};
