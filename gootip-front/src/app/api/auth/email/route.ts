import { type NextRequest, NextResponse } from 'next/server';

import {
  authorizeWithEmail,
  callbackPath,
  credentialsSchema,
  flowCookie,
  flowLifetime,
  oauthConfig,
} from '@/lib/storefront-oauth';
import { cookieOptions, sealCookie } from '@/lib/storefront-session';

const error = (message: string, status: number) =>
  NextResponse.json({ message }, { status, headers: { 'Cache-Control': 'no-store' } });

export const POST = async (request: NextRequest) => {
  try {
    const config = oauthConfig();
    if (request.headers.get('origin') !== config.origin)
      return error('Invalid request origin.', 403);
    const credentials = credentialsSchema.safeParse(await request.json().catch(() => null));
    if (!credentials.success) return error('Check the information you entered.', 400);
    const result = await authorizeWithEmail(config, credentials.data);
    if (!result.flow) {
      if (result.status === 429) return error('Too many attempts. Please try again later.', 429);
      if (result.status >= 500)
        return error('Authentication is unavailable. Please try again.', 502);
      const message =
        credentials.data.mode === 'sign-in'
          ? 'Could not sign in with those credentials.'
          : 'Could not create your account with those details.';
      return error(message, 400);
    }
    const response = NextResponse.json(
      { redirect: result.redirect },
      { headers: { 'Cache-Control': 'no-store' } },
    );
    response.cookies.set(flowCookie, sealCookie(flowCookie, result.flow), {
      ...cookieOptions,
      path: callbackPath,
      maxAge: flowLifetime,
    });
    return response;
  } catch {
    return error('Authentication is unavailable. Please try again.', 502);
  }
};
