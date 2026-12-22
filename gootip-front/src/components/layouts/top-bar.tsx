'use client';

import { Menu, Search, User } from 'lucide-react';
import Link from 'next/link';
import { useRouter } from 'next/navigation';
import { useEffect, useState } from 'react';

import { Avatar, AvatarFallback } from '@/components/ui/avatar';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuGroup,
  DropdownMenuLabel,
  DropdownMenuItem,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from '@/components/ui/menu';
import {
  STOREFRONT_PROFILE_NAME_EVENT,
  clearStorefrontProfileName,
  readStorefrontProfileName,
} from '@/lib/storefront-profile';

type TopBarProps = {
  oauthEnabled: boolean;
  signedIn: boolean;
};

export const TopBar = (props: TopBarProps) => {
  const { oauthEnabled, signedIn } = props;
  const router = useRouter();
  const [isSigningOut, setIsSigningOut] = useState(false);
  const [name, setName] = useState('');

  useEffect(() => {
    const readName = () => setName(readStorefrontProfileName());
    readName();
    // The custom event updates this tab; `storage` updates tabs where another tab changed localStorage.
    window.addEventListener(STOREFRONT_PROFILE_NAME_EVENT, readName);
    window.addEventListener('storage', readName);
    return () => {
      window.removeEventListener(STOREFRONT_PROFILE_NAME_EVENT, readName);
      window.removeEventListener('storage', readName);
    };
  }, []);

  const signOut = async () => {
    setIsSigningOut(true);
    let status = 0;
    const sendSignOut = async () => {
      const response = await fetch('/api/auth/sign-out', {
        method: 'POST',
        cache: 'no-store',
      });
      status = response.status;
    };

    try {
      if (navigator.locks) {
        await navigator.locks.request('gootip-storefront-session', sendSignOut);
      } else {
        await sendSignOut();
      }
      if (status === 204 || status === 502) {
        clearStorefrontProfileName();
        setName('');
      }
      if (status === 204) router.replace('/login');
      else if (status === 502) router.replace('/login?reason=sign-out-failed');
      else {
        setIsSigningOut(false);
        router.refresh();
      }
    } catch {
      setIsSigningOut(false);
      router.refresh();
    }
  };

  return (
    <header className="sticky top-0 z-50 border-b px-4 bg-lime-100">
      <div className="flex h-16 items-center gap-4">
        <div className="flex shrink-0 items-center">
          <Button aria-label="Open menu" size="icon" type="button" variant="ghost">
            <Menu />
          </Button>
        </div>
        <div className="flex flex-1 items-center justify-center">
          <div className="w-full max-w-md">
            <Input aria-label="Search products" placeholder="Search products…" type="search" />
            <Search className="pointer-events-none absolute top-1/2 right-3 size-4 -translate-y-1/2 text-muted-foreground" />
          </div>
        </div>
        <div className="flex shrink-0 items-center">
          <DropdownMenu>
            <DropdownMenuTrigger
              aria-label="Account"
              className="flex rounded-full outline-none focus-visible:ring-2 focus-visible:ring-ring"
            >
              <Avatar className="border border-gray-300">
                <AvatarFallback aria-hidden="true">
                  <User className="size-4" />
                </AvatarFallback>
              </Avatar>
            </DropdownMenuTrigger>
            <DropdownMenuContent align="end">
              {oauthEnabled && signedIn ? (
                <DropdownMenuGroup>
                  <DropdownMenuLabel>{name || 'Account'}</DropdownMenuLabel>
                  <DropdownMenuSeparator />
                  <DropdownMenuItem
                    closeOnClick
                    disabled={isSigningOut}
                    onClick={() => void signOut()}
                  >
                    {isSigningOut ? 'Signing out…' : 'Sign out'}
                  </DropdownMenuItem>
                </DropdownMenuGroup>
              ) : (
                <>
                  <DropdownMenuItem render={<Link href="/login" />}>Sign in</DropdownMenuItem>
                  <DropdownMenuItem render={<Link href="/signup" />}>Sign up</DropdownMenuItem>
                </>
              )}
            </DropdownMenuContent>
          </DropdownMenu>
        </div>
      </div>
    </header>
  );
};
