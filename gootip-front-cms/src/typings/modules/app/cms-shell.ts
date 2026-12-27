import type { CmsRole } from '@/lib/cms-session';

export type CmsShellProps = {
  isSigningOut: boolean;
  onSignOut: () => void;
  role: Exclude<CmsRole, 'user'>;
};
