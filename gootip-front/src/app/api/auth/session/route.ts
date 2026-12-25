import { type NextRequest, NextResponse } from 'next/server';

import {
  checkStorefrontAccessToken,
  oauthConfig,
  refreshTokens,
  revokeRefreshToken,
} from '@/lib/storefront-oauth';
import {
  clearStorefrontSessionCookie,
  readStorefrontSession,
  sealCookie,
  SESSION_COOKIE,
  storefrontSessionCookieOptions,
} from '@/lib/storefront-session';

const headers = { 'Cache-Control': 'no-store' };
const emptyResponse = (status: number) => new NextResponse(null, { status, headers });

export const GET = async (request: NextRequest) => {
  try {
    const config = oauthConfig();
    const session = readStorefrontSession(request.cookies.get(SESSION_COOKIE)?.value);
    const redirectTo = (path: string) =>
      NextResponse.redirect(new URL(path, config.origin), { status: 303, headers });
    if (!session) return clearStorefrontSessionCookie(redirectTo('/login?reason=session-expired'));

    // Recheck the current cookie before clearing it in case another tab has replaced it.
    const access = await checkStorefrontAccessToken(config, session.accessToken);
    if (access !== 'denied') return redirectTo('/');

    return clearStorefrontSessionCookie(redirectTo('/login?reason=access-denied'));
  } catch {
    return emptyResponse(503);
  }
};

const expiredSession = () => clearStorefrontSessionCookie(emptyResponse(401));
const deniedSession = () => clearStorefrontSessionCookie(emptyResponse(403));

export const POST = async (request: NextRequest) => {
  try {
    const config = oauthConfig();
    if (request.headers.get('origin') !== config.origin) return emptyResponse(403);

    const session = readStorefrontSession(request.cookies.get(SESSION_COOKIE)?.value);
    if (!session) return expiredSession();
    const access = await checkStorefrontAccessToken(config, session.accessToken);
    if (access === 'allowed') return emptyResponse(204);
    if (access === 'denied') {
      await revokeRefreshToken(config, session.refreshToken).catch(() => undefined);
      return deniedSession();
    }

    // A failed refresh can leave the original token consumed. End the session in that case.
    try {
      const tokens = await refreshTokens(config, session.refreshToken);
      if (!tokens || session.expiresAt <= Date.now()) return expiredSession();

      const refreshedAccess = await checkStorefrontAccessToken(config, tokens.accessToken);
      if (refreshedAccess !== 'allowed') {
        await revokeRefreshToken(config, tokens.refreshToken).catch(() => undefined);
        return refreshedAccess === 'denied' ? deniedSession() : expiredSession();
      }

      const updated = sealCookie(SESSION_COOKIE, {
        ...tokens,
        expiresAt: session.expiresAt,
      });
      const response = emptyResponse(204);
      response.cookies.set(
        SESSION_COOKIE,
        updated,
        storefrontSessionCookieOptions(session.expiresAt),
      );
      return response;
    } catch {
      return expiredSession();
    }
  } catch {
    return emptyResponse(503);
  }
};
