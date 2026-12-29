import { useCallback, useEffect, useRef, useState } from 'react';
import { matchPath, useLocation, useNavigate } from 'react-router';

import type { CmsRole } from '@/lib/cms-session';
import type { CmsStartupStatus } from '@/typings/routes';
import { endCmsSession } from '@/lib/auth-session';
import { authorizeCmsSessionSilently, getValidCmsSession } from '@/lib/cms-oauth';
import { clearCmsSession, getCmsSession, setCmsSession } from '@/lib/cms-session';
import { Routes } from '@/routes';

export const App = () => {
  const navigate = useNavigate();
  const { pathname } = useLocation();
  const isAuthRoute = Boolean(
    matchPath('/login', pathname) || matchPath('/auth/callback', pathname),
  );
  const [postSignInPath, setPostSignInPath] = useState<string | null>(() => {
    const session = getCmsSession();
    if (!session || session.role === 'user' || session.expiresAt <= Date.now()) return null;
    return '/';
  });
  const isSignedIn = postSignInPath !== null;
  const [startupStatus, setStartupStatus] = useState<CmsStartupStatus>(() =>
    isSignedIn || isAuthRoute ? 'ready' : 'pending',
  );
  const startupAuthorization = useRef<ReturnType<typeof authorizeCmsSessionSilently> | null>(null);
  const [loginNotice, setLoginNotice] = useState<string | null>(null);
  const [isSigningOut, setIsSigningOut] = useState(false);
  const callbackHandled = useRef(false);

  const handleComplete = useCallback(
    async (role: CmsRole | null, returnTo?: string) => {
      if (callbackHandled.current) return;
      callbackHandled.current = true;
      if (role === null) {
        clearCmsSession();
        setLoginNotice('Your session could not be restored. Sign in again to continue.');
        void navigate('/login', { replace: true });
        callbackHandled.current = false;
        return;
      }
      if (role === 'user') {
        void navigate('/login', { replace: true });
        try {
          await endCmsSession();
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
      setPostSignInPath(returnTo ?? '/');
    },
    [navigate],
  );

  useEffect(() => {
    if (isAuthRoute) {
      startupAuthorization.current = null;
      return;
    }
    if (startupStatus !== 'pending') return;

    let active = true;
    startupAuthorization.current ??= authorizeCmsSessionSilently().catch(() => ({
      status: 'invalid',
    }));
    void startupAuthorization.current.then((result) => {
      if (!active) return;
      startupAuthorization.current = null;
      if (result.status === 'authorized') {
        if (result.session.role !== 'user') setCmsSession(result.session);
        void handleComplete(result.session.role);
        setStartupStatus('ready');
        return;
      }
      setStartupStatus(result.status === 'interaction-required' ? 'ready' : result.status);
    });

    return () => {
      active = false;
    };
  }, [handleComplete, isAuthRoute, startupStatus]);

  const handleSignOut = useCallback(async () => {
    setIsSigningOut(true);
    let notice: string | null = null;
    try {
      await endCmsSession();
    } catch {
      notice = 'Signed out of the CMS. Auth could not confirm that its session ended.';
    } finally {
      setPostSignInPath(null);
      setLoginNotice(notice);
      callbackHandled.current = false;
      setIsSigningOut(false);
    }
  }, []);

  useEffect(() => {
    if (!isSignedIn || isSigningOut) return;
    const session = getCmsSession();
    if (!session) {
      setPostSignInPath(null);
      setLoginNotice('Your session expired. Sign in again to continue.');
      callbackHandled.current = false;
      return;
    }

    let active = true;
    let checking = false;
    let timeout: number;
    const expireSession = async () => {
      if (checking) return;
      checking = true;
      const validSession = await getValidCmsSession();
      if (!active) return;
      if (validSession) {
        checking = false;
        scheduleExpiry(validSession.expiresAt);
        return;
      }
      setPostSignInPath(null);
      setLoginNotice('Your session expired. Sign in again to continue.');
      callbackHandled.current = false;
      try {
        await endCmsSession();
      } catch {
        setLoginNotice(
          'Your session expired. Auth could not confirm sign-out; sign in again after ending your Auth session.',
        );
      }
    };
    const scheduleExpiry = (expiresAt: number) => {
      window.clearTimeout(timeout);
      timeout = window.setTimeout(() => void expireSession(), Math.max(0, expiresAt - Date.now()));
    };
    scheduleExpiry(session.expiresAt);
    const handleVisibilityChange = () => {
      if (document.visibilityState === 'visible') void expireSession();
    };
    document.addEventListener('visibilitychange', handleVisibilityChange);
    return () => {
      active = false;
      window.clearTimeout(timeout);
      document.removeEventListener('visibilitychange', handleVisibilityChange);
    };
  }, [isSignedIn, isSigningOut]);

  return (
    <Routes
      isSigningOut={isSigningOut}
      loginNotice={loginNotice}
      onComplete={handleComplete}
      onRetryStartup={() => setStartupStatus('pending')}
      onSignOut={handleSignOut}
      postSignInPath={postSignInPath}
      startupStatus={startupStatus}
    />
  );
};
