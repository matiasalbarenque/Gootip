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
    <div className="cms-shell">
      <aside aria-label="CMS sidebar" className="cms-sidebar">
        <div className="cms-brand">
          <span aria-hidden="true" className="cms-brand-mark">
            G
          </span>
          <span>Gootip CMS</span>
        </div>
        <nav aria-label="Main navigation" className="cms-navigation">
          <span aria-current="page" className="cms-navigation-item">
            <Home aria-hidden="true" />
            Home
          </span>
        </nav>
        <div className="cms-sidebar-footer">
          <span className="cms-role">{role}</span>
          <button
            className="cms-sign-out"
            disabled={isSigningOut}
            onClick={onSignOut}
            type="button"
          >
            <LogOut aria-hidden="true" />
            {isSigningOut ? 'Signing out…' : 'Sign out'}
          </button>
        </div>
      </aside>
      <div className="cms-content">
        <header className="cms-page-header">
          <h1 id="home-title">Home</h1>
        </header>
        <main aria-labelledby="home-title" className="cms-home-page" />
      </div>
    </div>
  );
};
