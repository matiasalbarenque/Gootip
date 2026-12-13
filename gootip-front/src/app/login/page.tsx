import { AuthPageLayout } from '@/components/auth/auth-page-layout';
import { LoginPageModule } from '@/modules/app/login';

const LoginPage = () => (
  <AuthPageLayout>
    <LoginPageModule />
  </AuthPageLayout>
);

export default LoginPage;
