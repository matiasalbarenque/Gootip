import 'server-only';
import { createCipheriv, createDecipheriv, randomBytes } from 'node:crypto';

import type { NextResponse } from 'next/server';
import { z } from 'zod';

export const SESSION_COOKIE = 'gootip_session';
export const cookieOptions = { httpOnly: true, secure: true, sameSite: 'lax', path: '/' } as const;
export const storefrontSessionCookieOptions = (expiresAt: number) => ({
  ...cookieOptions,
  expires: new Date(expiresAt),
  maxAge: Math.max(0, Math.floor((expiresAt - Date.now()) / 1000)),
});

export const clearStorefrontSessionCookie = (response: NextResponse) => {
  response.cookies.set(SESSION_COOKIE, '', { ...cookieOptions, maxAge: 0 });
  return response;
};

const sessionSchema = z.object({
  accessToken: z.string().min(1),
  accessTokenExpiresAt: z.number().int(),
  refreshToken: z.string().min(1),
  expiresAt: z.number().int(),
});

const key = () => {
  const encoded = process.env.STOREFRONT_SESSION_KEY ?? '';
  if (!/^[\da-f]{64}$/i.test(encoded)) throw new Error('Invalid storefront session key.');
  return Buffer.from(encoded, 'hex');
};

export const sealCookie = (purpose: string, payload: object) => {
  const iv = randomBytes(12);
  const cipher = createCipheriv('aes-256-gcm', key(), iv);
  cipher.setAAD(Buffer.from(purpose));
  const data = Buffer.concat([cipher.update(JSON.stringify(payload), 'utf8'), cipher.final()]);
  const encoded = [
    'v1',
    iv.toString('base64url'),
    data.toString('base64url'),
    cipher.getAuthTag().toString('base64url'),
  ].join('.');
  if (encoded.length > 3800) throw new Error('Storefront cookie exceeds the size limit.');
  return encoded;
};

export const openCookie = <Schema extends z.ZodType>(
  purpose: string,
  value: string | undefined,
  schema: Schema,
): z.output<Schema> | null => {
  if (!value || value.length > 3800) return null;
  const [version, iv, data, tag, extra] = value.split('.');
  if (version !== 'v1' || !iv || !data || !tag || extra !== undefined) return null;
  try {
    const nonce = Buffer.from(iv, 'base64url');
    const authTag = Buffer.from(tag, 'base64url');
    if (nonce.length !== 12 || authTag.length !== 16) return null;
    const cipher = createDecipheriv('aes-256-gcm', key(), nonce);
    cipher.setAAD(Buffer.from(purpose));
    cipher.setAuthTag(authTag);
    const plaintext = Buffer.concat([
      cipher.update(Buffer.from(data, 'base64url')),
      cipher.final(),
    ]);
    return schema.parse(JSON.parse(plaintext.toString('utf8')));
  } catch {
    return null;
  }
};

export const readStorefrontSession = (value: string | undefined) => {
  const session = openCookie(SESSION_COOKIE, value, sessionSchema);
  return session && session.expiresAt > Date.now() ? session : null;
};
