import { Hono } from 'hono';
import { cors } from 'hono/cors';

import type { AppAuth } from './auth/auth.js';

interface CreateAppOptions {
  additionalFrontendURLs?: string[];
  auth: Pick<AppAuth, 'handler'>;
  frontendURL: string;
  issuer: string;
  oauthEnabled?: boolean;
}

export const createApp = ({
  auth,
  additionalFrontendURLs = [],
  frontendURL,
  issuer,
  oauthEnabled,
}: CreateAppOptions) => {
  const app = new Hono();

  const handleAuth = async (request: Request) => {
    try {
      return await auth.handler(request);
    } catch {
      return Response.json({ error: 'service_unavailable' }, { status: 503 });
    }
  };

  app.get('/health', (context) => context.json({ status: 'ok' }));

  if (oauthEnabled) {
    app.on(
      'GET',
      [
        '/.well-known/openid-configuration',
        '/.well-known/oauth-authorization-server',
      ],
      (context) => handleAuth(context.req.raw),
    );
  } else {
    app.get('/.well-known/openid-configuration', (context) =>
      context.json({
        issuer,
        jwks_uri: new URL('/api/auth/jwks', issuer).toString(),
      }),
    );
  }

  const allowedOrigins = new Set([frontendURL, ...additionalFrontendURLs]);
  app.use(
    '/api/auth/*',
    cors({
      origin: (origin) => (allowedOrigins.has(origin) ? origin : ''),
      credentials: true,
      allowHeaders: ['Content-Type', 'Authorization'],
      allowMethods: ['GET', 'POST', 'OPTIONS'],
      exposeHeaders: oauthEnabled
        ? ['set-auth-token']
        : ['set-auth-token', 'set-auth-jwt'],
    }),
  );

  app.on(['GET', 'POST'], '/api/auth/*', (context) =>
    handleAuth(context.req.raw),
  );

  return app;
};

export type App = ReturnType<typeof createApp>;
