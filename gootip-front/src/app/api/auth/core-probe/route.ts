import { type NextRequest, NextResponse } from 'next/server';
import { z } from 'zod';

import { checkStorefrontAccessToken, oauthConfig } from '@/lib/storefront-oauth';
import {
  clearStorefrontSessionCookie,
  readStorefrontSession,
  SESSION_COOKIE,
} from '@/lib/storefront-session';

const result = (status: number) =>
  NextResponse.json({ ok: status === 200 }, { status, headers: { 'Cache-Control': 'no-store' } });

export const GET = async (request: NextRequest) => {
  const session = readStorefrontSession(request.cookies.get(SESSION_COOKIE)?.value);
  if (!session) return result(401);

  try {
    const access = await checkStorefrontAccessToken(oauthConfig(), session.accessToken);
    if (access === 'expired') return result(401);
    if (access === 'denied') return clearStorefrontSessionCookie(result(403));

    const core = z.url({ protocol: /^https?$/ }).parse(process.env.STOREFRONT_CORE_URL);
    const response = await fetch(new URL('/api/admin/products?page=1&limit=1', core), {
      headers: { Authorization: `Bearer ${session.accessToken}` },
      cache: 'no-store',
      redirect: 'error',
      signal: AbortSignal.timeout(10_000),
    });
    await response.arrayBuffer();
    return result([200, 401, 403].includes(response.status) ? response.status : 502);
  } catch {
    return result(502);
  }
};
