import { type NextRequest, NextResponse } from 'next/server';

import {
  callbackPath,
  checkStorefrontAccessToken,
  exchangeCode,
  flowCookie,
  flowSchema,
  matchesCallback,
  oauthConfig,
  revokeRefreshToken,
} from '@/lib/storefront-oauth';
import {
  cookieOptions,
  openCookie,
  sealCookie,
  SESSION_COOKIE,
  storefrontSessionCookieOptions,
} from '@/lib/storefront-session';

export const GET = async (request: NextRequest) => {
  const response = (body: string, status: number) =>
    new NextResponse(body, {
      status,
      headers: { 'Cache-Control': 'no-store', 'Referrer-Policy': 'no-referrer' },
    });

  try {
    const config = oauthConfig();
    const flow = openCookie(flowCookie, request.cookies.get(flowCookie)?.value, flowSchema);
    const callback = new URL(config.callback);
    callback.pathname = request.nextUrl.pathname;
    callback.search = request.nextUrl.search;
    if (
      request.headers.get('host') !== config.callback.host ||
      !flow ||
      flow.expiresAt <= Date.now() ||
      !matchesCallback(callback, config, flow.state)
    ) {
      return response(
        'Invalid or expired sign-in request. Start again from the sign-in page.',
        400,
      );
    }
    const session = await exchangeCode(config, callback.searchParams.get('code')!, flow.verifier);
    const access = await checkStorefrontAccessToken(config, session.accessToken);
    const allowed = access === 'allowed';
    const redirect = NextResponse.redirect(
      new URL(allowed ? '/' : '/login?reason=access-denied', config.origin),
      {
        status: 303,
        headers: { 'Cache-Control': 'no-store', 'Referrer-Policy': 'no-referrer' },
      },
    );
    redirect.cookies.set(flowCookie, '', { ...cookieOptions, path: callbackPath, maxAge: 0 });
    if (allowed) {
      redirect.cookies.set(
        SESSION_COOKIE,
        sealCookie(SESSION_COOKIE, session),
        storefrontSessionCookieOptions(session.expiresAt),
      );
    } else {
      await revokeRefreshToken(config, session.refreshToken).catch(() => undefined);
    }
    return redirect;
  } catch {
    return response('Could not complete sign-in. Start again from the sign-in page.', 502);
  }
};
