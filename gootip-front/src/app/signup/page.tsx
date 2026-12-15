import { AuthPageLayout } from '@/components/auth/auth-page-layout';
import { storefrontOAuthEnabled } from '@/lib/storefront-oauth';
import { SignUpPageModule } from '@/modules/app/signup';

const SignUpPage = () => (
  <AuthPageLayout>
    <SignUpPageModule oauthEnabled={storefrontOAuthEnabled()} />
  </AuthPageLayout>
);

export default SignUpPage;
