import { AuthPageLayout } from '@/components/auth/auth-page-layout';
import { storefrontOAuthEnabled } from '@/lib/storefront-oauth';
import { LoginPageModule } from '@/modules/app/login';

const LoginPage = () => (
  <AuthPageLayout>
    <LoginPageModule oauthEnabled={storefrontOAuthEnabled()} />
  </AuthPageLayout>
);

export default LoginPage;
