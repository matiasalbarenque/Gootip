import type { AuthCallbackPageProps } from '@/typings/modules/app/auth-callback-page';
import type { CmsShellProps } from '@/typings/modules/app/cms-shell';

export type CmsStartupStatus = 'pending' | 'ready' | 'unavailable' | 'invalid';

export type RoutesProps = CmsShellProps & {
  isSignedIn: boolean;
  loginNotice: string | null;
  onComplete: AuthCallbackPageProps['onComplete'];
  onRetryStartup: () => void;
  startupStatus: CmsStartupStatus;
};
