'use client';

import { usePathname, useRouter } from 'next/navigation';
import { useEffect } from 'react';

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
