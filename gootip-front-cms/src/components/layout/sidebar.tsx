import { LogOut } from 'lucide-react';
import { NavLink } from 'react-router';

import type { SidebarProps } from '@/typings/components/layout/sidebar';
import { CmsLogo } from '@/components/layout/cms-logo';

export const Sidebar = (props: SidebarProps) => {
  const { isSigningOut, navigation, onNavigate, onSignOut } = props;

  return (
    <aside
      aria-label="CMS sidebar"
      className="flex flex-1 flex-col bg-background px-[0.9rem] pt-3 pb-4 md:w-60 md:flex-none md:border-r md:border-border md:pt-5"
    >
      <div className="hidden px-2 pt-1 pb-6 md:block">
        <CmsLogo />
      </div>
      <nav aria-label="Main navigation" className="flex flex-col gap-1">
        {navigation.map(({ path, label, Icon }) => (
          <NavLink
            className="flex min-h-11 items-center gap-[0.7rem] rounded-[0.55rem] px-3 text-[0.9rem] font-[550] text-muted-foreground hover:bg-accent aria-[current=page]:bg-accent aria-[current=page]:text-foreground md:min-h-10"
            end
            key={path}
            onClick={onNavigate}
            to={path}
          >
            <Icon aria-hidden="true" className="size-4 shrink-0" />
            {label}
          </NavLink>
        ))}
      </nav>
      <div className="mt-auto flex flex-col border-t border-border px-[0.35rem] pt-4">
        <button
          className="flex min-h-11 cursor-pointer items-center gap-[0.65rem] rounded-lg px-[0.65rem] text-left text-muted-foreground hover:bg-accent hover:text-foreground disabled:cursor-wait disabled:opacity-64 md:min-h-[2.4rem]"
          disabled={isSigningOut}
          onClick={onSignOut}
          type="button"
        >
          <LogOut aria-hidden="true" className="size-4 shrink-0" />
          {isSigningOut ? 'Signing out…' : 'Sign out'}
        </button>
      </div>
    </aside>
  );
};
