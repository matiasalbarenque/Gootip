import type { z } from 'zod';

import type { categoryEditSchema } from '@/pages/categories/categories-edit-schema';

export type CategoryFormValues = z.infer<typeof categoryEditSchema>;
