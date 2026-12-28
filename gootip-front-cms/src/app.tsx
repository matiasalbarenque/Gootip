import { useCallback, useEffect, useRef, useState } from 'react';
import { useNavigate } from 'react-router';

import type { CmsRole } from '@/lib/cms-session';
import { endAuthSession } from '@/lib/auth-session';
import { clearCmsSession, getCmsSession } from '@/lib/cms-session';
import { Routes } from '@/routes';

export const App = () => {
  const navigate = useNavigate();
  const [signedInRole, setSignedInRole] = useState<Exclude<CmsRole, 'user'> | null>(() => {
    const session = getCmsSession();
    if (!session || session.role === 'user' || session.expiresAt <= Date.now()) return null;
    return session.role;
  });
  const [loginNotice, setLoginNotice] = useState<string | null>(null);
  const [isSigningOut, setIsSigningOut] = useState(false);
  const callbackHandled = useRef(false);

  const handleComplete = useCallback(
    async (role: CmsRole) => {
      if (callbackHandled.current) return;
      callbackHandled.current = true;
      if (role === 'user') {
        clearCmsSession();
        void navigate('/login', { replace: true });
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
      setLoginNotice(null);
      setSignedInRole(role);
    },
    [navigate],
  );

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
      callbackHandled.current = false;
      setIsSigningOut(false);
    }
  }, []);

  useEffect(() => {
    if (!signedInRole || isSigningOut) return;
    const session = getCmsSession();
    if (!session) {
      setSignedInRole(null);
      setLoginNotice('Your session expired. Sign in again to continue.');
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

  return (
    <Routes
      isSignedIn={signedInRole !== null}
      isSigningOut={isSigningOut}
      loginNotice={loginNotice}
      onComplete={handleComplete}
      onSignOut={handleSignOut}
    />
  );
};
