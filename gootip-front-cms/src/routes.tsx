import { Navigate, Route, Routes as RouterRoutes } from 'react-router';

import type { RoutesProps } from '@/typings/routes';
import { AuthCallbackPage } from '@/modules/app/auth-callback-page';
import { CmsShell } from '@/modules/app/cms-shell';
import { CategoriesEdit } from '@/pages/categories/categories-edit';
import { CategoriesList } from '@/pages/categories/categories-list';
import { LoginPage } from '@/pages/login-page';

export const Routes = (props: RoutesProps) => {
  const { isSignedIn, isSigningOut, loginNotice, onComplete, onSignOut } = props;

  return (
    <RouterRoutes>
      <Route
        path="login"
        element={isSignedIn ? <Navigate replace to="/" /> : <LoginPage notice={loginNotice} />}
      />
      <Route
        path="auth/callback"
        element={
          isSignedIn ? <Navigate replace to="/" /> : <AuthCallbackPage onComplete={onComplete} />
        }
      />
      <Route
        path="*"
        element={
          isSignedIn ? (
            <CmsShell isSigningOut={isSigningOut} onSignOut={onSignOut} />
          ) : (
            <Navigate replace to="/login" />
          )
        }
      >
        <Route index element={null} />
        <Route path="categories" element={<CategoriesList />} />
        <Route path="categories/edit" element={<CategoriesEdit key="new" />} />
        <Route path="categories/:categoryId/edit" element={<CategoriesEdit key="edit" />} />
        <Route
          path="categories/:categoryId/view"
          element={<CategoriesEdit key="view" readOnly />}
        />
        <Route path="*" element={<Navigate replace to="/" />} />
      </Route>
    </RouterRoutes>
  );
};
