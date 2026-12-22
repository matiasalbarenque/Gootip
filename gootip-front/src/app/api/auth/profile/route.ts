import { type NextRequest, NextResponse } from 'next/server';

import { fetchUserName, oauthConfig } from '@/lib/storefront-oauth';
import { readStorefrontSession, SESSION_COOKIE } from '@/lib/storefront-session';

export const GET = async (request: NextRequest) => {
  const response = (body: unknown, status: number) =>
    NextResponse.json(body, { status, headers: { 'Cache-Control': 'no-store' } });

  try {
    const config = oauthConfig();
    const origin = request.headers.get('origin');
    if (origin && origin !== config.origin) return response({ error: 'Forbidden' }, 403);

    const session = readStorefrontSession(request.cookies.get(SESSION_COOKIE)?.value);
    if (!session || session.accessTokenExpiresAt <= Date.now()) {
      return response({ error: 'Session expired' }, 401);
    }

    const name = await fetchUserName(config, session.accessToken);
    return response({ name: name ?? null }, 200);
  } catch {
    return response({ error: 'Could not load profile' }, 502);
  }
};
