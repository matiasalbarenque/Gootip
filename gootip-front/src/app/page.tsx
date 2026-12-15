import { cookies } from 'next/headers';
import { redirect } from 'next/navigation';

import { TopBar } from '@/components/layouts/top-bar';
import { storefrontOAuthEnabled } from '@/lib/storefront-oauth';
import { readStorefrontSession, SESSION_COOKIE } from '@/lib/storefront-session';

const Home = async () => {
  if (storefrontOAuthEnabled()) {
    const cookieStore = await cookies();
    if (!readStorefrontSession(cookieStore.get(SESSION_COOKIE)?.value)) redirect('/login');
  }

  return (
    <div>
      <TopBar />
      <main />
    </div>
  );
};

export default Home;
