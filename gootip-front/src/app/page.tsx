import { cookies } from 'next/headers';
import { redirect } from 'next/navigation';

import { TopBar } from '@/components/layouts/top-bar';
import { storefrontOAuthEnabled } from '@/lib/storefront-oauth';
import { readStorefrontSession, SESSION_COOKIE } from '@/lib/storefront-session';
import { StorefrontSessionNavigation } from '@/modules/app/auth-session';

const Home = async () => {
  const oauthEnabled = storefrontOAuthEnabled();
  let signedIn = false;
  let name: string | undefined;
  if (oauthEnabled) {
    const cookieStore = await cookies();
    const cookie = cookieStore.get(SESSION_COOKIE)?.value;
    const session = readStorefrontSession(cookie);
    signedIn = Boolean(session);
    name = session?.name;
    if (!signedIn) redirect(cookie ? '/login?reason=session-expired' : '/login');
  }

  return (
    <div>
      {oauthEnabled && <StorefrontSessionNavigation />}
      <TopBar oauthEnabled={oauthEnabled} signedIn={signedIn} name={name} />
      <main />
    </div>
  );
};

export default Home;
