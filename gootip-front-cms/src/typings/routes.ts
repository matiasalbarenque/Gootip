import type { AuthCallbackPageProps } from '@/typings/modules/app/auth-callback-page';
import type { CmsShellProps } from '@/typings/modules/app/cms-shell';

export type RoutesProps = CmsShellProps & {
  loginNotice: string | null;
  onComplete: AuthCallbackPageProps['onComplete'];
  postSignInPath: string | null;
};
