import { Home, LogOut } from 'lucide-react';

import type { CmsRole } from '@/lib/cms-session';

type CmsShellProps = {
  isSigningOut: boolean;
  onSignOut: () => void;
  role: Exclude<CmsRole, 'user'>;
};

export const CmsShell = (props: CmsShellProps) => {
  const { isSigningOut, onSignOut, role } = props;

  return (
    <div className="flex min-h-screen bg-[#fafaf9]">
      <aside
        aria-label="CMS sidebar"
        className="flex min-h-screen w-60 shrink-0 flex-col border-r border-black/8 bg-white px-[0.9rem] pt-5 pb-4 [@media(width<=640px)]:w-48 [@media(width<=640px)]:px-[0.65rem]"
      >
        <div className="flex items-center gap-[0.7rem] px-2 pt-1 pb-6 text-[0.95rem] font-[650]">
          <span
            aria-hidden="true"
            className="grid size-8 place-items-center rounded-[0.55rem] bg-foreground font-bold text-white"
          >
            G
          </span>
          <span>Gootip CMS</span>
        </div>
        <nav aria-label="Main navigation" className="flex flex-col gap-1">
          <span
            aria-current="page"
            className="flex min-h-10 items-center gap-[0.7rem] rounded-[0.55rem] bg-[#f5f5f4] px-3 text-[0.9rem] font-[550] text-foreground"
          >
            <Home aria-hidden="true" className="size-4 shrink-0" />
            Home
          </span>
        </nav>
        <div className="mt-auto flex flex-col gap-3 border-t border-black/8 px-[0.35rem] pt-4">
          <span className="text-xs font-semibold text-stone-500 capitalize">{role}</span>
          <button
            className="flex min-h-[2.4rem] cursor-pointer items-center gap-[0.65rem] rounded-lg px-[0.65rem] text-left text-muted-foreground hover:bg-[#f5f5f4] hover:text-foreground disabled:cursor-wait disabled:opacity-64"
            disabled={isSigningOut}
            onClick={onSignOut}
            type="button"
          >
            <LogOut aria-hidden="true" className="size-4 shrink-0" />
            {isSigningOut ? 'Signing out…' : 'Sign out'}
          </button>
        </div>
      </aside>
      <div className="flex min-w-0 flex-1 flex-col">
        <header className="border-b border-black/8 bg-white px-8 py-6 [@media(width<=640px)]:px-5">
          <h1 id="home-title" className="text-[1.35rem] font-semibold tracking-tight">
            Home
          </h1>
        </header>
        <main aria-labelledby="home-title" className="min-h-0 flex-1 p-8" />
      </div>
    </div>
  );
};
