import { LogOut } from 'lucide-react';
import { NavLink } from 'react-router';

import type { SidebarProps } from '@/typings/components/layout/sidebar';

export const Sidebar = (props: SidebarProps) => {
  const { isSigningOut, navigation, onSignOut } = props;

  return (
    <aside
      aria-label="CMS sidebar"
      className="flex min-h-screen w-48 shrink-0 flex-col border-r border-border bg-background px-[0.65rem] pt-5 pb-4 sm:w-60 sm:px-[0.9rem]"
    >
      <div className="flex items-center gap-[0.7rem] px-2 pt-1 pb-6 text-[0.95rem] font-[650]">
        <span
          aria-hidden="true"
          className="grid size-8 place-items-center rounded-[0.55rem] bg-foreground font-bold text-background"
        >
          G
        </span>
        <span>Gootip CMS</span>
      </div>
      <nav aria-label="Main navigation" className="flex flex-col gap-1">
        {navigation.map(({ path, label, Icon }) => (
          <NavLink
            className="flex min-h-10 items-center gap-[0.7rem] rounded-[0.55rem] px-3 text-[0.9rem] font-[550] text-muted-foreground hover:bg-accent aria-[current=page]:bg-accent aria-[current=page]:text-foreground"
            end
            key={path}
            to={path}
          >
            <Icon aria-hidden="true" className="size-4 shrink-0" />
            {label}
          </NavLink>
        ))}
      </nav>
      <div className="mt-auto flex flex-col border-t border-border px-[0.35rem] pt-4">
        <button
          className="flex min-h-[2.4rem] cursor-pointer items-center gap-[0.65rem] rounded-lg px-[0.65rem] text-left text-muted-foreground hover:bg-accent hover:text-foreground disabled:cursor-wait disabled:opacity-64"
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
