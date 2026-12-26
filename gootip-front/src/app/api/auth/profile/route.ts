import { type NextRequest, NextResponse } from 'next/server';

import { checkStorefrontAccessToken, fetchUserName, oauthConfig } from '@/lib/storefront-oauth';
import {
  clearStorefrontSessionCookie,
  readStorefrontSession,
  SESSION_COOKIE,
} from '@/lib/storefront-session';

export const GET = async (request: NextRequest) => {
  const response = (body: unknown, status: number) =>
    NextResponse.json(body, { status, headers: { 'Cache-Control': 'no-store' } });

  try {
    const config = oauthConfig();
    const origin = request.headers.get('origin');
    if (origin && origin !== config.origin) return response({ error: 'Forbidden' }, 403);

    const session = readStorefrontSession(request.cookies.get(SESSION_COOKIE)?.value);
    if (!session) return response({ error: 'Session expired' }, 401);

    const access = await checkStorefrontAccessToken(config, session.accessToken);
    if (access === 'expired') return response({ error: 'Session expired' }, 401);
    if (access === 'denied') {
      return clearStorefrontSessionCookie(response({ error: 'Access denied' }, 403));
    }

    const name = await fetchUserName(config, session.accessToken);
    return response({ name: name ?? null }, 200);
  } catch {
    return response({ error: 'Could not load profile' }, 502);
  }
};
