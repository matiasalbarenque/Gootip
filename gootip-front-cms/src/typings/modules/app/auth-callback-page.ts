import type { CmsRole } from '@/lib/cms-session';

export type AuthCallbackPageProps = {
  onComplete: (role: CmsRole | null, returnTo?: string) => void;
};
