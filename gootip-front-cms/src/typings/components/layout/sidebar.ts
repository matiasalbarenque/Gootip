import type { LucideIcon } from 'lucide-react';

import type { CmsRole } from '@/lib/cms-session';

export type SidebarProps = {
  navigation: ReadonlyArray<{ path: string; label: string; Icon: LucideIcon }>;
  role: Exclude<CmsRole, 'user'>;
};
