import { z } from 'zod';

const envSchema = z.object({
  NEXT_PUBLIC_BETTER_AUTH_URL: z.url({ protocol: /^https?$/ }),
});

export const ENV = envSchema.parse({
  NEXT_PUBLIC_BETTER_AUTH_URL: process.env.NEXT_PUBLIC_BETTER_AUTH_URL,
});
