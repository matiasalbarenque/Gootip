import { Navigate, Route, Routes as RouterRoutes } from 'react-router';

import type { RoutesProps } from '@/typings/routes';
import { AuthCallbackPage } from '@/modules/app/auth-callback-page';
import { CmsShell } from '@/modules/app/cms-shell';
import { CategoriesEdit } from '@/pages/categories/categories-edit';
import { CategoriesList } from '@/pages/categories/categories-list';
import { LoginPage } from '@/pages/login-page';

export const Routes = (props: RoutesProps) => {
  const { isSigningOut, loginNotice, onComplete, onSignOut, postSignInPath } = props;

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
      <Route
        path="*"
        element={
          postSignInPath ? (
            <CmsShell isSigningOut={isSigningOut} onSignOut={onSignOut} />
          ) : (
            <Navigate replace to="/login" />
          )
        }
      >
        <Route index element={null} />
        <Route path="categories" element={<CategoriesList />} />
        <Route path="categories/edit" element={<CategoriesEdit key="new" />} />
        <Route path="categories/edit/:categoryId" element={<CategoriesEdit key="edit" />} />
        <Route path="*" element={<Navigate replace to="/" />} />
      </Route>
    </RouterRoutes>
  );
};
