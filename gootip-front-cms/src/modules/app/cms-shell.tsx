import { Home, Tags } from 'lucide-react';
import { Outlet } from 'react-router';

import type { CmsShellProps } from '@/typings/modules/app/cms-shell';
import { MainLayout } from '@/components/layout/main-layout';
import { Sidebar } from '@/components/layout/sidebar';
import { Toolbar } from '@/components/layout/toolbar';

const navigation = [
  { path: '/', label: 'Home', Icon: Home },
  { path: '/categories', label: 'Categories', Icon: Tags },
];

export const CmsShell = (props: CmsShellProps) => {
  const { isSigningOut, onSignOut } = props;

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
      <Outlet />
    </MainLayout>
  );
};
