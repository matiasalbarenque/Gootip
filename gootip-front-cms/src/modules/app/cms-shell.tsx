import { Home, Tags } from 'lucide-react';
import { matchPath, Outlet, useLocation } from 'react-router';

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
  const { pathname } = useLocation();
  const currentPage = navigation.find(({ path }) => matchPath(path, pathname)) ?? navigation[0];

  return (
    <MainLayout
      sidebar={
        <Sidebar isSigningOut={isSigningOut} navigation={navigation} onSignOut={onSignOut} />
      }
      toolbar={<Toolbar isSigningOut={isSigningOut} onSignOut={onSignOut} />}
    >
      <h1 className="mb-4 text-[1.475rem] font-semibold tracking-tight">{currentPage.label}</h1>
      <Outlet />
    </MainLayout>
  );
};
