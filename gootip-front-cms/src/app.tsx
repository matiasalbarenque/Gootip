import { useCallback, useEffect, useRef, useState } from 'react';
import { matchPath, useLocation, useNavigate } from 'react-router';

import type { CmsRole } from '@/lib/cms-session';
import type { CmsStartupStatus } from '@/typings/routes';
import { endCmsSession } from '@/lib/auth-session';
import {
  getCmsSessionForRequest,
  renewCmsSession,
  subscribeToCmsAuthorization,
} from '@/lib/cms-oauth';
import { clearCmsSession, getCmsSession } from '@/lib/cms-session';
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
  const [loginNotice, setLoginNotice] = useState<string | null>(null);
  const [isRenewalUnavailable, setIsRenewalUnavailable] = useState(false);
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
    if (isAuthRoute || startupStatus !== 'pending') return;

    let active = true;
    void renewCmsSession().then((result) => {
      if (!active) return;
      if (result.status === 'authorized') {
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
      setIsRenewalUnavailable(false);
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

    let timeout: number;
    const renewIfExpired = () => {
      void getCmsSessionForRequest();
    };
    const scheduleExpiry = (expiresAt: number) => {
      window.clearTimeout(timeout);
      timeout = window.setTimeout(renewIfExpired, Math.max(0, expiresAt - Date.now()));
    };
    const unsubscribe = subscribeToCmsAuthorization((result) => {
      if (result.status === 'authorized' && result.session.role !== 'user') {
        setIsRenewalUnavailable(false);
        scheduleExpiry(result.session.expiresAt);
        return;
      }
      if (result.status === 'unavailable') {
        window.clearTimeout(timeout);
        setIsRenewalUnavailable(true);
        return;
      }

      setIsRenewalUnavailable(false);
      setPostSignInPath(null);
      callbackHandled.current = false;
      if (result.status === 'authorized') {
        void handleComplete(result.session.role);
        return;
      }
      setLoginNotice('Your session expired. Sign in again to continue.');
    });
    scheduleExpiry(session.expiresAt);
    const handleVisibilityChange = () => {
      if (document.visibilityState === 'visible') renewIfExpired();
    };
    document.addEventListener('visibilitychange', handleVisibilityChange);
    return () => {
      unsubscribe();
      window.clearTimeout(timeout);
      document.removeEventListener('visibilitychange', handleVisibilityChange);
    };
  }, [handleComplete, isSignedIn, isSigningOut]);

  return (
    <Routes
      isSigningOut={isSigningOut}
      loginNotice={loginNotice}
      onComplete={handleComplete}
      onRetrySession={isRenewalUnavailable ? () => void getCmsSessionForRequest() : undefined}
      onRetryStartup={() => setStartupStatus('pending')}
      onSignOut={handleSignOut}
      postSignInPath={postSignInPath}
      startupStatus={startupStatus}
    />
  );
};
