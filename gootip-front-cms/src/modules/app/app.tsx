import { useCallback, useEffect, useRef, useState } from 'react';

import type { CmsRole } from '@/lib/cms-session';
import { endAuthSession } from '@/lib/auth-session';
import { clearCmsSession, getCmsSession } from '@/lib/cms-session';

import { LoginPage } from '../../pages/login-page';
import { AuthCallbackPage } from './auth-callback-page';
import { CmsShell } from './cms-shell';

export const App = () => {
  const [signedInRole, setSignedInRole] = useState<Exclude<CmsRole, 'user'> | null>(null);
  const [loginNotice, setLoginNotice] = useState<string | null>(null);
  const [isSigningOut, setIsSigningOut] = useState(false);
  const callbackHandled = useRef(false);

  const handleComplete = useCallback(async (role: CmsRole) => {
    if (callbackHandled.current) return;
    callbackHandled.current = true;
    if (role === 'user') {
      clearCmsSession();
      window.history.replaceState(null, '', '/login');
      try {
        await endAuthSession();
      } catch {
        setLoginNotice(
          'Access denied. Auth could not confirm sign-out; sign in again after ending your Auth session.',
        );
        callbackHandled.current = false;
        return;
      }
      setLoginNotice('Access denied. Only editor and admin accounts can enter the CMS.');
      callbackHandled.current = false;
      return;
    }
    window.history.replaceState(null, '', '/');
    setLoginNotice(null);
    setSignedInRole(role);
  }, []);

  const handleSignOut = useCallback(async () => {
    setIsSigningOut(true);
    let notice: string | null = null;
    try {
      await endAuthSession();
    } catch {
      notice = 'Signed out of the CMS. Auth could not confirm that its session ended.';
    } finally {
      clearCmsSession();
      setSignedInRole(null);
      setLoginNotice(notice);
      window.history.replaceState(null, '', '/login');
      callbackHandled.current = false;
      setIsSigningOut(false);
    }
  }, []);

  useEffect(() => {
    if (
      !signedInRole &&
      window.location.pathname !== '/login' &&
      window.location.pathname !== '/auth/callback'
    ) {
      window.history.replaceState(null, '', '/login');
    }
  }, [signedInRole]);

  useEffect(() => {
    if (!signedInRole || isSigningOut) return;
    const session = getCmsSession();
    if (!session) {
      setSignedInRole(null);
      setLoginNotice('Your session expired. Sign in again to continue.');
      window.history.replaceState(null, '', '/login');
      callbackHandled.current = false;
      return;
    }

    let expired = false;
    const expireSession = async () => {
      if (expired || Date.now() < session.expiresAt) return;
      expired = true;
      clearCmsSession();
      setSignedInRole(null);
      setLoginNotice('Your session expired. Sign in again to continue.');
      window.history.replaceState(null, '', '/login');
      callbackHandled.current = false;
      try {
        await endAuthSession();
      } catch {
        setLoginNotice(
          'Your session expired. Auth could not confirm sign-out; sign in again after ending your Auth session.',
        );
      }
    };
    const timeout = window.setTimeout(
      () => void expireSession(),
      Math.max(0, session.expiresAt - Date.now()),
    );
    const handleVisibilityChange = () => {
      if (document.visibilityState === 'visible') void expireSession();
    };
    document.addEventListener('visibilitychange', handleVisibilityChange);
    return () => {
      window.clearTimeout(timeout);
      document.removeEventListener('visibilitychange', handleVisibilityChange);
    };
  }, [isSigningOut, signedInRole]);

  if (signedInRole) {
    return <CmsShell isSigningOut={isSigningOut} onSignOut={handleSignOut} role={signedInRole} />;
  }

  if (window.location.pathname === '/auth/callback') {
    return <AuthCallbackPage onComplete={handleComplete} />;
  }

  return <LoginPage notice={loginNotice} />;
};
