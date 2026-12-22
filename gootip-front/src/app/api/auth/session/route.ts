import { type NextRequest, NextResponse } from 'next/server';

import { oauthConfig, refreshTokens } from '@/lib/storefront-oauth';
import {
  cookieOptions,
  readStorefrontSession,
  sealCookie,
  SESSION_COOKIE,
  storefrontSessionCookieOptions,
} from '@/lib/storefront-session';

const emptyResponse = (status: number) =>
  new NextResponse(null, { status, headers: { 'Cache-Control': 'no-store' } });

const expiredSession = () => {
  const response = emptyResponse(401);
  response.cookies.set(SESSION_COOKIE, '', { ...cookieOptions, maxAge: 0 });
  return response;
};

export const POST = async (request: NextRequest) => {
  try {
    const config = oauthConfig();
    if (request.headers.get('origin') !== config.origin) return emptyResponse(403);

    const session = readStorefrontSession(request.cookies.get(SESSION_COOKIE)?.value);
    if (!session) return expiredSession();
    if (session.accessTokenExpiresAt > Date.now()) return emptyResponse(204);

    // A failed refresh can leave the original token consumed. End the session in that case.
    try {
      const tokens = await refreshTokens(config, session.refreshToken);
      if (!tokens || session.expiresAt <= Date.now()) return expiredSession();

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
