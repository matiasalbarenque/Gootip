import type { AppEnv } from '../config/env.js';
import type { AppAuth } from './auth.js';

/** Provision once through Better Auth's server-only administration API. */
export const registerStorefrontOAuthClient = (
  auth: AppAuth,
  env: AppEnv,
  headers: Headers,
) => {
  if (!env.AUTH_OAUTH_RESOURCE) {
    throw new Error(
      'AUTH_OAUTH_RESOURCE must be set before registering the storefront client.',
    );
  }

  return auth.api.adminCreateOAuthClient({
    headers,
    body: {
      application_type: 'web',
      client_name: 'Gootip Storefront',
      redirect_uris: [new URL('/api/auth/callback', env.FRONTEND_URL).href],
      scope: 'openid profile offline_access',
      token_endpoint_auth_method: 'client_secret_basic',
      grant_types: ['authorization_code', 'refresh_token'],
      response_types: ['code'],
      require_pkce: true,
      skip_consent: true,
    },
  });
};
