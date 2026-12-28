import { z } from 'zod';

export const categoryEditSchema = z.object({
  name: z.string().trim().min(2, 'Enter at least 2 characters.').max(120),
});
