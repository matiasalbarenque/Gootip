import { cookies } from 'next/headers';
import { redirect } from 'next/navigation';

import { TopBar } from '@/components/layouts/top-bar';
import { storefrontOAuthEnabled } from '@/lib/storefront-oauth';
import { readStorefrontSession, SESSION_COOKIE } from '@/lib/storefront-session';
import { StorefrontSessionNavigation } from '@/modules/app/auth-session';

const Home = async () => {
  const oauthEnabled = storefrontOAuthEnabled();
  if (oauthEnabled) {
    const cookieStore = await cookies();
    const cookie = cookieStore.get(SESSION_COOKIE)?.value;
    if (!readStorefrontSession(cookie))
      redirect(cookie ? '/login?reason=session-expired' : '/login');
  }

  return (
    <div>
      {oauthEnabled && <StorefrontSessionNavigation />}
      <TopBar />
      <main />
    </div>
  );
};

export default Home;
