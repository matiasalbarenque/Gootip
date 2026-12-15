import { type NextRequest, NextResponse } from 'next/server';

import { oauthConfig, revokeRefreshToken } from '@/lib/storefront-oauth';
import { cookieOptions, readStorefrontSession, SESSION_COOKIE } from '@/lib/storefront-session';

const response = (status: number, clearCookie = false) => {
  const result = new NextResponse(null, { status, headers: { 'Cache-Control': 'no-store' } });
  if (clearCookie) result.cookies.set(SESSION_COOKIE, '', { ...cookieOptions, maxAge: 0 });
  return result;
};

export const POST = async (request: NextRequest) => {
  try {
    const config = oauthConfig();
    if (request.headers.get('origin') !== config.origin) return response(403);

    const session = readStorefrontSession(request.cookies.get(SESSION_COOKIE)?.value);
    if (!session) return response(204, true);

    try {
      await revokeRefreshToken(config, session.refreshToken);
      return response(204, true);
    } catch {
      // End this browser session even if Auth is temporarily unable to revoke the grant.
      return response(502, true);
    }
  } catch {
    return response(503);
  }
};
