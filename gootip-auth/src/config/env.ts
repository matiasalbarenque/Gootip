import { z } from 'zod';

const optionalNonEmptyString = z.preprocess(
  (value) => (value === '' ? undefined : value),
  z.string().min(1).optional(),
);

const additionalFrontendURLsSchema = z
  .string()
  .default('')
  .transform((value) =>
    value
      .split(',')
      .map((origin) => origin.trim())
      .filter(Boolean),
  )
  .pipe(
    z.array(
      z.url().refine((origin) => {
        const url = new URL(origin);
        return url.origin === origin && !url.search && !url.hash;
      }, 'Frontend entries must be origins without paths, queries, or fragments.'),
    ),
  );

const envSchema = z
  .object({
    PORT: z.coerce.number().int().min(1).max(65535).default(3000),
    POSTGRES_DB_HOST: z.string().min(1),
    POSTGRES_DB_PORT: z.coerce.number().int().min(1).max(65535),
    POSTGRES_DB_NAME: z.string().min(1),
    AUTH_PG_POOL_MAX: z.coerce.number().int().min(1).max(81).default(2),
    AUTH_RATE_LIMIT_ENABLED: z.enum(['true', 'false']).default('true'),
    POSTGRES_DB_USER: z.string().min(1),
    POSTGRES_DB_PASSWORD: z.string().min(1),
    POSTGRES_SSL_MODE: z.enum(['disable', 'verify-full']).default('disable'),
    POSTGRES_CA_PATH: optionalNonEmptyString,
    BETTER_AUTH_SECRET: z.string().min(32),
    BETTER_AUTH_URL: z.url(),
    JWT_AUDIENCE: z.string().min(1),
    AUTH_OAUTH_RESOURCE: z.preprocess(
      (value) => (value === '' ? undefined : value),
      z
        .url()
        .refine((value) => !value.includes('#'))
        .optional(),
    ),
    AUTH_CMS_OTP_REQUIRED: z.enum(['true', 'false']).default('false'),
    AUTH_CMS_OTP_QUEUE_URL: z.preprocess(
      (value) => (value === '' ? undefined : value),
      z.url().optional(),
    ),
    AUTH_CMS_OTP_SQS_ENDPOINT: z.preprocess(
      (value) => (value === '' ? undefined : value),
      z.enum(['http://127.0.0.1:4566', 'http://floci:4566']).optional(),
    ),
    FRONTEND_URL: z.url(),
    ADDITIONAL_FRONTEND_URLS: additionalFrontendURLsSchema,
    SECRET_ARN: optionalNonEmptyString,
    DB_RUNTIME_SECRET_ARN: optionalNonEmptyString,
    AUTH_RATE_LIMIT_RULES: z
      .string()
      .default(
        '/sign-in/*:10:3,/sign-up/*:10:3,/request-password-reset:60:3,/forget-password/*:60:3',
      ),
  })
  .refine((env) => !env.SECRET_ARN || env.DB_RUNTIME_SECRET_ARN, {
    message: 'DB_RUNTIME_SECRET_ARN must be set when SECRET_ARN is set.',
    path: ['DB_RUNTIME_SECRET_ARN'],
  })
  .refine(
    (env) =>
      !env.AUTH_CMS_OTP_SQS_ENDPOINT ||
      (env.AUTH_CMS_OTP_QUEUE_URL && !env.SECRET_ARN),
    {
      message:
        'The local SQS endpoint requires a queue URL and is unavailable in Lambda.',
      path: ['AUTH_CMS_OTP_SQS_ENDPOINT'],
    },
  )
  .refine(
    (env) =>
      !env.AUTH_CMS_OTP_QUEUE_URL ||
      env.AUTH_CMS_OTP_SQS_ENDPOINT ||
      env.AUTH_CMS_OTP_QUEUE_URL.startsWith('https://'),
    {
      message:
        'The CMS OTP queue URL must use HTTPS outside the local emulator.',
      path: ['AUTH_CMS_OTP_QUEUE_URL'],
    },
  )
  .refine(
    (env) => env.POSTGRES_SSL_MODE !== 'verify-full' || env.POSTGRES_CA_PATH,
    {
      message: 'POSTGRES_CA_PATH must be set when PostgreSQL TLS is enabled.',
      path: ['POSTGRES_CA_PATH'],
    },
  );

export type AppEnv = z.infer<typeof envSchema>;

export const parseRateLimitRules = (value: string) =>
  Object.fromEntries(
    value.split(',').map((entry) => {
      const [path, window, max] = entry.split(':');
      if (!path || !path.startsWith('/') || !window || !max) {
        throw new Error(
          'AUTH_RATE_LIMIT_RULES must contain path:window:max entries.',
        );
      }
      const parsedWindow = Number(window);
      const parsedMax = Number(max);
      if (
        !Number.isInteger(parsedWindow) ||
        parsedWindow < 1 ||
        !Number.isInteger(parsedMax) ||
        parsedMax < 1
      ) {
        throw new Error(
          'AUTH_RATE_LIMIT_RULES windows and maxima must be positive integers.',
        );
      }
      return [path, { window: parsedWindow, max: parsedMax }];
    }),
  );

export const readEnv = (
  source: Record<string, string | undefined> = process.env,
): AppEnv => envSchema.parse(source);
