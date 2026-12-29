import type { AppEnv } from '../config/env.js';
import type { AppAuth } from './auth.js';

export const CMS_ORIGIN = 'http://cms.gootip.localhost:5173';
export const CMS_CALLBACK = `${CMS_ORIGIN}/auth/callback`;
export const CMS_LOCAL_ORIGINS = [CMS_ORIGIN, 'http://localhost:5173'];
export const AUTH_CONTAINER_ORIGIN = 'http://auth.gootip.localhost:3000';

export const getCmsOAuthPermissions = (enableRefresh: boolean) => {
  const grants: Array<'authorization_code' | 'refresh_token'> = [
    'authorization_code',
  ];
  if (enableRefresh) grants.push('refresh_token');
  return {
    scope: enableRefresh ? 'openid profile offline_access' : 'openid profile',
    grant_types: grants,
  };
};

/** Create the public CMS client through Better Auth's authenticated admin API. */
export const registerCmsOAuthClient = (
  auth: AppAuth,
  env: AppEnv,
  headers: Headers,
  enableRefresh = false,
) => {
  if (!env.AUTH_OAUTH_RESOURCE) {
    throw new Error(
      'AUTH_OAUTH_RESOURCE must be set before registering the CMS client.',
    );
  }
  if (!env.ADDITIONAL_FRONTEND_URLS.includes(CMS_ORIGIN)) {
    throw new Error(
      'The CMS origin must be present in ADDITIONAL_FRONTEND_URLS.',
    );
  }

  return auth.api.adminCreateOAuthClient({
    headers,
    body: {
      application_type: 'web',
      client_name: 'Gootip CMS',
      redirect_uris: [CMS_CALLBACK],
      ...getCmsOAuthPermissions(enableRefresh),
      resources: [env.AUTH_OAUTH_RESOURCE],
      token_endpoint_auth_method: 'none',
      response_types: ['code'],
      require_pkce: true,
      skip_consent: true,
    },
  });
};
