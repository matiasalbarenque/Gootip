import { AuthPageLayout } from '@/components/auth/auth-page-layout';
import { SignUpPageModule } from '@/modules/app/signup';

const SignUpPage = () => (
  <AuthPageLayout>
    <SignUpPageModule />
  </AuthPageLayout>
);

export default SignUpPage;
