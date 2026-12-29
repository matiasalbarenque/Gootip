import { Avatar } from '@base-ui/react/avatar';
import { Dialog } from '@base-ui/react/dialog';
import { Menu } from '@base-ui/react/menu';
import { LogOut, Menu as MenuIcon, UserRound, X } from 'lucide-react';
import { useEffect, useState } from 'react';

import type { ToolbarProps } from '@/typings/components/layout/toolbar';
import { CmsLogo } from '@/components/layout/cms-logo';
import { ColorThemeToggle } from '@/components/layout/color-theme-toggle';
import { Sidebar } from '@/components/layout/sidebar';
import { Button } from '@/components/ui/button';

export const Toolbar = (props: ToolbarProps) => {
  const { isSigningOut, navigation, onSignOut } = props;
  const [isNavigationOpen, setIsNavigationOpen] = useState(false);

  useEffect(() => {
    if (!isNavigationOpen) return;

    const desktop = window.matchMedia('(min-width: 48rem)');
    const closeOnDesktop = () => {
      if (desktop.matches) setIsNavigationOpen(false);
    };

    closeOnDesktop();
    desktop.addEventListener('change', closeOnDesktop);
    return () => desktop.removeEventListener('change', closeOnDesktop);
  }, [isNavigationOpen]);

  return (
    <div className="grid grid-cols-[minmax(0,1fr)_auto_minmax(0,1fr)] items-center md:flex md:justify-end">
      <Dialog.Root open={isNavigationOpen} onOpenChange={setIsNavigationOpen}>
        <Dialog.Trigger
          aria-label="Open navigation"
          render={
            <Button
              className="justify-self-start sm:max-md:size-11 md:hidden"
              size="icon-xl"
              variant="ghost"
            />
          }
        >
          <MenuIcon aria-hidden="true" />
        </Dialog.Trigger>
        <Dialog.Portal>
          <Dialog.Backdrop className="fixed inset-0 z-50 bg-black/40 motion-safe:transition-opacity motion-safe:duration-240 motion-safe:ease-out motion-safe:data-ending-style:opacity-0 motion-safe:data-ending-style:duration-200 motion-safe:data-starting-style:opacity-0 md:hidden" />
          <Dialog.Popup className="fixed inset-y-0 left-0 z-50 flex w-72 max-w-[85vw] flex-col overflow-y-auto overscroll-contain border-r border-border bg-background shadow-lg outline-none motion-safe:transition-transform motion-safe:duration-280 motion-safe:ease-[cubic-bezier(0.22,1,0.36,1)] motion-safe:data-ending-style:-translate-x-[calc(100%+1.5rem)] motion-safe:data-ending-style:duration-200 motion-safe:data-ending-style:ease-in motion-safe:data-starting-style:-translate-x-[calc(100%+1.5rem)] md:hidden">
            <div className="flex items-center justify-between border-b border-border py-2 pr-3 pl-5">
              <Dialog.Title className="font-semibold">Navigation</Dialog.Title>
              <Dialog.Close
                aria-label="Close navigation"
                render={<Button className="sm:max-md:size-11" size="icon-xl" variant="ghost" />}
              >
                <X aria-hidden="true" />
              </Dialog.Close>
            </div>
            <Sidebar
              isSigningOut={isSigningOut}
              navigation={navigation}
              onNavigate={() => setIsNavigationOpen(false)}
              onSignOut={onSignOut}
            />
          </Dialog.Popup>
        </Dialog.Portal>
      </Dialog.Root>
      <div className="md:hidden">
        <CmsLogo />
      </div>
      <div className="flex items-center justify-self-end md:gap-2">
        <ColorThemeToggle className="max-md:size-11 sm:max-md:size-11" />
        <Menu.Root>
          <Menu.Trigger
            aria-label="Account menu"
            className="group flex size-11 cursor-pointer items-center justify-center rounded-full outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2 md:size-9"
          >
            <Avatar.Root className="inline-flex size-9 items-center justify-center rounded-full border border-input bg-accent text-foreground motion-safe:group-data-popup-open:animate-avatar-press">
              <Avatar.Fallback aria-hidden="true">
                <UserRound className="size-4" />
              </Avatar.Fallback>
            </Avatar.Root>
          </Menu.Trigger>
          <Menu.Portal>
            <Menu.Positioner align="end" className="z-50" sideOffset={8}>
              <Menu.Popup className="min-w-36 rounded-lg border border-input bg-background p-1 text-foreground shadow-md outline-none">
                <Menu.Item
                  className="flex min-h-9 cursor-pointer items-center gap-2 rounded-md px-3 text-sm outline-none data-disabled:cursor-wait data-disabled:opacity-60 data-highlighted:bg-accent"
                  disabled={isSigningOut}
                  onClick={onSignOut}
                >
                  <LogOut aria-hidden="true" className="size-4" />
                  {isSigningOut ? 'Signing out…' : 'Sign out'}
                </Menu.Item>
              </Menu.Popup>
            </Menu.Positioner>
          </Menu.Portal>
        </Menu.Root>
      </div>
    </div>
  );
};
