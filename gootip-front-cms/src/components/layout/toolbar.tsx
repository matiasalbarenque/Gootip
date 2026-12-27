import { Avatar } from '@base-ui/react/avatar';
import { Menu } from '@base-ui/react/menu';
import { LogOut, UserRound } from 'lucide-react';

import type { ToolbarProps } from '@/typings/components/layout/toolbar';

export const Toolbar = (props: ToolbarProps) => {
  const { isSigningOut, onSignOut } = props;

  return (
    <div className="flex justify-end">
      <Menu.Root>
        <Menu.Trigger
          aria-label="Account menu"
          className="group flex cursor-pointer rounded-full outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2"
        >
          <Avatar.Root className="inline-flex size-9 items-center justify-center rounded-full border border-input bg-stone-100 text-foreground motion-safe:group-data-popup-open:animate-avatar-press">
            <Avatar.Fallback aria-hidden="true">
              <UserRound className="size-4" />
            </Avatar.Fallback>
          </Avatar.Root>
        </Menu.Trigger>
        <Menu.Portal>
          <Menu.Positioner align="end" className="z-50" sideOffset={8}>
            <Menu.Popup className="min-w-36 rounded-lg border border-input bg-background p-1 text-foreground shadow-md outline-none">
              <Menu.Item
                className="flex min-h-9 cursor-pointer items-center gap-2 rounded-md px-3 text-sm outline-none data-disabled:cursor-wait data-disabled:opacity-60 data-highlighted:bg-stone-100"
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
  );
};
