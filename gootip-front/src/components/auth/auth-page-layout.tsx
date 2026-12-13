import type { ReactNode } from 'react';

import { LoginBackground } from '@/components/auth/login-background';

export const AuthPageLayout = (props: { children: ReactNode }) => {
  const { children } = props;

  return (
    <main className="flex min-h-screen items-center justify-center overflow-hidden p-4">
      <LoginBackground />
      <div className="z-10 flex w-full justify-center">{children}</div>
    </main>
  );
};
