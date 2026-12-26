'use client';

import { usePathname, useRouter } from 'next/navigation';
import { useEffect } from 'react';

import { clearStorefrontProfileName, writeStorefrontProfileName } from '@/lib/storefront-profile';
import { useAuthStore } from '@/stores/auth.store';

// Read the expiry for navigation. The API verifies the token signature.
const getExpiresAt = (token: string) => {
  const parts = token.split('.');
  const payload = parts[1];
  if (parts.length !== 3 || !payload) return null;

  try {
    const json = atob(payload.replaceAll('-', '+').replaceAll('_', '/'));
    const claims = JSON.parse(json) as { exp?: number } | null;
    const exp = claims?.exp;
    return typeof exp === 'number' && Number.isFinite(exp * 1000) ? exp * 1000 : null;
  } catch {
    return null;
  }
};

export const AuthSessionNavigation = () => {
  const authStore = useAuthStore();
  const accessToken = authStore.accessToken;
  const pathname = usePathname();
  const router = useRouter();

  useEffect(() => {
    if (!accessToken) {
      if (pathname === '/') router.replace('/login');
      return;
    }

    const expiresAt = getExpiresAt(accessToken);
    const expireSession = () => {
      const currentSession = useAuthStore.getState();
      if (currentSession.accessToken !== accessToken) return;

      currentSession.clearSession('expired');
      if (pathname !== '/login') router.replace('/login');
    };

    if (expiresAt === null || expiresAt <= Date.now()) {
      expireSession();
      return;
    }

    if (pathname === '/login' || pathname === '/signup') router.replace('/');

    const timer = window.setTimeout(expireSession, expiresAt - Date.now());
    const checkExpiration = () => {
      if (expiresAt <= Date.now()) expireSession();
    };
    document.addEventListener('visibilitychange', checkExpiration);

    return () => {
      window.clearTimeout(timer);
      document.removeEventListener('visibilitychange', checkExpiration);
    };
  }, [accessToken, pathname, router]);

  return null;
};

export const StorefrontSessionNavigation = (props: { restoreSession?: boolean }) => {
  const { restoreSession = false } = props;
  const router = useRouter();

  useEffect(() => {
    const endSession = (reason: 'session-expired' | 'access-denied') => {
      clearStorefrontProfileName();
      router.replace(`/login?reason=${reason}`);
    };
    if (!navigator.locks) {
      if (restoreSession) endSession('session-expired');
      return;
    }
    let active = true;

    // Hold the same-origin lock until the browser has applied any replacement cookie.
    const check = () => {
      void navigator.locks.request('gootip-storefront-session', async () => {
        if (!active) return;
        try {
          const response = await fetch('/api/auth/session', { method: 'POST', cache: 'no-store' });
          if (!active) return;
          if (response.status === 401) {
            endSession('session-expired');
            return;
          }
          if (response.status === 403) {
            endSession('access-denied');
            return;
          }
          if (!response.ok) {
            if (restoreSession) endSession('session-expired');
            return;
          }
          if (restoreSession) {
            router.refresh();
            return;
          }

          const profileResponse = await fetch('/api/auth/profile', { cache: 'no-store' });
          if (!active) return;
          if (profileResponse.status === 401) {
            endSession('session-expired');
            return;
          }
          if (profileResponse.status === 403) {
            endSession('access-denied');
            return;
          }
          if (!profileResponse.ok) return;

          const profile = (await profileResponse.json()) as { name: string | null };
          writeStorefrontProfileName(profile.name);
        } catch {
          if (active) router.replace('/login?reason=session-expired');
        }
      });
    };

    check();
    const onVisibilityChange = () => {
      if (document.visibilityState === 'visible') check();
    };
    document.addEventListener('visibilitychange', onVisibilityChange);
    return () => {
      active = false;
      document.removeEventListener('visibilitychange', onVisibilityChange);
    };
  }, [restoreSession, router]);

  return null;
};
