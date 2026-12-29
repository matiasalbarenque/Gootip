import { createRemoteJWKSet, jwtVerify } from 'jose';

import type { CatalogPrincipal } from './auth.js';
import { normalizePrincipal } from './request-context.js';

type LocalJwtOptions = {
  issuer: string;
  audience: string;
  jwksUrl: string;
};

type LocalJwtRequest = {
  headers: { authorization?: string };
  catalogPrincipal?: CatalogPrincipal;
};

export const createLocalJwtMiddleware = ({
  issuer,
  audience,
  jwksUrl,
}: LocalJwtOptions) => {
  const keys = createRemoteJWKSet(new URL(jwksUrl));

  return async (
    request: LocalJwtRequest,
    _response: unknown,
    next: () => void,
  ): Promise<void> => {
    const token = /^Bearer +(\S+)$/i.exec(
      request.headers.authorization ?? '',
    )?.[1];
    if (token) {
      try {
        const { payload } = await jwtVerify(token, keys, {
          algorithms: ['RS256'],
          issuer,
          audience,
          requiredClaims: ['exp', 'sub'],
        });
        const principal = normalizePrincipal(payload);
        if (principal) request.catalogPrincipal = principal;
      } catch {
        // Leave the request unauthenticated when token verification fails.
      }
    }
    next();
  };
};

export const localJwtOptionsFromEnv = (
  env: NodeJS.ProcessEnv,
): LocalJwtOptions | undefined => {
  if (env.CORE_LOCAL_AUTH_ENABLED !== 'true') return undefined;
  if (env.NODE_ENV !== 'development') {
    throw new Error('Core local authorization requires NODE_ENV=development.');
  }

  const issuer = env.CORE_LOCAL_AUTH_ISSUER?.trim();
  const audience = env.CORE_LOCAL_AUTH_AUDIENCE?.trim();
  const jwksUrl = env.CORE_LOCAL_AUTH_JWKS_URL?.trim();
  if (!issuer || !audience || !jwksUrl) {
    throw new Error(
      'Core local authorization requires an issuer, audience, and JWKS URL.',
    );
  }

  return { issuer, audience, jwksUrl };
};
