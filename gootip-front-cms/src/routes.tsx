import { Link, Navigate, Route, Routes as RouterRoutes } from 'react-router';

import type { RoutesProps } from '@/typings/routes';
import { AuthCard } from '@/components/layout/auth-card';
import { Button } from '@/components/ui/button';
import { AuthCallbackPage } from '@/modules/app/auth-callback-page';
import { CmsShell } from '@/modules/app/cms-shell';
import { CategoriesEdit } from '@/pages/categories/categories-edit';
import { CategoriesList } from '@/pages/categories/categories-list';
import { LoginPage } from '@/pages/login-page';

const startupMessages = {
  pending: { title: 'Checking your session', description: 'Connecting to Auth…' },
  unavailable: {
    title: 'Auth is unavailable',
    description: 'Your session could not be checked. Try again to continue.',
  },
  invalid: {
    title: 'Session could not be restored',
    description: 'Auth returned an unexpected response. Sign in again to continue.',
  },
};

export const Routes = (props: RoutesProps) => {
  const {
    isSigningOut,
    loginNotice,
    onComplete,
    onRetrySession,
    onRetryStartup,
    onSignOut,
    postSignInPath,
    startupStatus,
  } = props;

  const protectedContent =
    startupStatus === 'ready' ? (
      postSignInPath ? (
        <CmsShell
          isSigningOut={isSigningOut}
          onRetrySession={onRetrySession}
          onSignOut={onSignOut}
        />
      ) : (
        <Navigate replace to="/login" />
      )
    ) : (
      <main className="flex min-h-screen items-center justify-center p-4">
        <AuthCard announceChanges {...startupMessages[startupStatus]}>
          {startupStatus === 'unavailable' && (
            <Button className="w-full" onClick={onRetryStartup}>
              Retry
            </Button>
          )}
          {startupStatus === 'invalid' && (
            <Link
              className="block text-center text-sm font-semibold text-foreground underline underline-offset-[0.2em]"
              to="/login"
              replace
            >
              Return to sign in
            </Link>
          )}
        </AuthCard>
      </main>
    );

  return (
    <RouterRoutes>
      <Route
        path="login"
        element={postSignInPath ? <Navigate replace to="/" /> : <LoginPage notice={loginNotice} />}
      />
      <Route
        path="auth/callback"
        element={
          postSignInPath ? (
            <Navigate replace to={postSignInPath} />
          ) : (
            <AuthCallbackPage onComplete={onComplete} />
          )
        }
      />
      <Route path="*" element={protectedContent}>
        <Route index element={null} />
        <Route path="categories" element={<CategoriesList />} />
        <Route path="categories/edit" element={<CategoriesEdit key="new" />} />
        <Route path="categories/edit/:categoryId" element={<CategoriesEdit key="edit" />} />
        <Route path="*" element={<Navigate replace to="/" />} />
      </Route>
    </RouterRoutes>
  );
};
