import { cookies } from 'next/headers';
import { redirect } from 'next/navigation';

import { TopBar } from '@/components/layouts/top-bar';
import {
  checkStorefrontAccessToken,
  oauthConfig,
  storefrontOAuthEnabled,
} from '@/lib/storefront-oauth';
import { readStorefrontSession, SESSION_COOKIE } from '@/lib/storefront-session';
import { StorefrontSessionNavigation } from '@/modules/app/auth-session';

const Home = async () => {
  const oauthEnabled = storefrontOAuthEnabled();
  let signedIn = false;
  if (oauthEnabled) {
    const cookieStore = await cookies();
    const cookie = cookieStore.get(SESSION_COOKIE)?.value;
    const session = readStorefrontSession(cookie);
    if (!session) redirect(cookie ? '/login?reason=session-expired' : '/login');
    const access = await checkStorefrontAccessToken(oauthConfig(), session.accessToken);
    if (access === 'denied') redirect('/api/auth/session');
    if (access === 'expired') return <StorefrontSessionNavigation restoreSession />;
    signedIn = true;
  }

  return (
    <div>
      {oauthEnabled && <StorefrontSessionNavigation />}
      <TopBar oauthEnabled={oauthEnabled} signedIn={signedIn} />
      <main />
    </div>
  );
};

export default Home;
