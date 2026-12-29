import { z } from 'zod';

import { getCmsSessionForRequest } from '@/lib/cms-oauth';
import { getCmsSession } from '@/lib/cms-session';

type CoreRequest = {
  method?: 'GET' | 'POST' | 'PATCH';
  body?: object;
  signal?: AbortSignal;
};

const errorSchema = z.object({ message: z.string().min(1) });

export class CoreRequestError extends Error {}

export const requestCore = async (path: string, options: CoreRequest = {}) => {
  const coreUrl = import.meta.env.VITE_CORE_URL?.trim().replace(/\/+$/, '');
  if (!coreUrl) throw new CoreRequestError('VITE_CORE_URL must be configured.');

  const { method = 'GET', body, signal } = options;
  const headers = new Headers({ Accept: 'application/json' });
  if (body !== undefined) headers.set('Content-Type', 'application/json');

  if (method !== 'GET') {
    signal?.throwIfAborted();
    const authorization = await getCmsSessionForRequest();
    signal?.throwIfAborted();
    if (authorization.status === 'unavailable') {
      throw new CoreRequestError('Auth is unavailable. Try saving again to continue.');
    }
    if (
      authorization.status !== 'authorized' ||
      authorization.session.role === 'user' ||
      authorization.session !== getCmsSession()
    ) {
      throw new CoreRequestError('Your session expired. Sign in again to continue.');
    }
    headers.set('Authorization', `Bearer ${authorization.session.accessToken}`);
  }

  const timeout = AbortSignal.timeout(10_000);
  const response = await fetch(`${coreUrl}${path}`, {
    method,
    headers,
    credentials: 'omit',
    cache: 'no-store',
    body: body === undefined ? undefined : JSON.stringify(body),
    signal: signal ? AbortSignal.any([signal, timeout]) : timeout,
  });

  if (!response.ok) {
    if (response.status === 409) {
      const error = errorSchema.safeParse(await response.json().catch(() => undefined));
      if (error.success) throw new CoreRequestError(error.data.message);
    }
    if (response.status === 404)
      throw new CoreRequestError('The requested item could not be found.');
    if (response.status === 401 || response.status === 403) {
      throw new CoreRequestError('Your session does not have permission to perform this action.');
    }
    throw new CoreRequestError(`The request failed (HTTP ${response.status}).`);
  }

  return response;
};
