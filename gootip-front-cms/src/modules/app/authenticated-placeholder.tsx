import type { CmsRole } from '@/lib/cms-session';

type AuthenticatedPlaceholderProps = {
  isSigningOut: boolean;
  onSignOut: () => void;
  role: Exclude<CmsRole, 'user'>;
};

export const AuthenticatedPlaceholder = (props: AuthenticatedPlaceholderProps) => {
  const { isSigningOut, onSignOut, role } = props;

  return (
    <main className="signed-in-placeholder">
      <div className="signed-in-controls">
        <p>Signed in as {role}.</p>
        <button className="logout-button" disabled={isSigningOut} onClick={onSignOut} type="button">
          {isSigningOut ? 'Signing out…' : 'Sign out'}
        </button>
      </div>
    </main>
  );
};
