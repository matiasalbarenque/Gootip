import { Home, Tags } from 'lucide-react';
import { Outlet } from 'react-router';

import type { CmsShellProps } from '@/typings/modules/app/cms-shell';
import { MainLayout } from '@/components/layout/main-layout';
import { Sidebar } from '@/components/layout/sidebar';
import { Toolbar } from '@/components/layout/toolbar';
import { Alert, AlertAction, AlertTitle } from '@/components/ui/alert';
import { Button } from '@/components/ui/button';

const navigation = [
  { path: '/', label: 'Home', Icon: Home },
  { path: '/categories', label: 'Categories', Icon: Tags },
];

export const CmsShell = (props: CmsShellProps) => {
  const { isSigningOut, onRetrySession, onSignOut } = props;

  return (
    <MainLayout
      sidebar={
        <div className="hidden shrink-0 md:flex">
          <Sidebar isSigningOut={isSigningOut} navigation={navigation} onSignOut={onSignOut} />
        </div>
      }
      toolbar={
        <Toolbar isSigningOut={isSigningOut} navigation={navigation} onSignOut={onSignOut} />
      }
    >
      {onRetrySession && (
        <Alert className="mb-4" variant="warning">
          <AlertTitle>Auth is unavailable. Retry to renew your session.</AlertTitle>
          <AlertAction>
            <Button onClick={onRetrySession} size="sm">
              Retry session
            </Button>
          </AlertAction>
        </Alert>
      )}
      <Outlet />
    </MainLayout>
  );
};
