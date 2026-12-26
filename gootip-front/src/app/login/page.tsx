import { AuthPageLayout } from '@/components/auth/auth-page-layout';
import { storefrontOAuthEnabled } from '@/lib/storefront-oauth';
import { LoginPageModule } from '@/modules/app/login';

const LoginPage = async (props: { searchParams: Promise<{ reason?: string | string[] }> }) => {
  const { reason } = await props.searchParams;
  const oauthEnabled = storefrontOAuthEnabled();
  return (
    <AuthPageLayout>
      <LoginPageModule
        accessDenied={oauthEnabled && reason === 'access-denied'}
        oauthEnabled={oauthEnabled}
        sessionExpired={oauthEnabled && reason === 'session-expired'}
        signOutFailed={oauthEnabled && reason === 'sign-out-failed'}
      />
    </AuthPageLayout>
  );
};

export default LoginPage;
