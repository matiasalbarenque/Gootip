import type { SidebarProps } from '@/typings/components/layout/sidebar';

export type ToolbarProps = Pick<SidebarProps, 'isSigningOut' | 'navigation' | 'onSignOut'>;
