import type { LucideIcon } from 'lucide-react';

export type SidebarProps = {
  isSigningOut: boolean;
  navigation: ReadonlyArray<{ path: string; label: string; Icon: LucideIcon }>;
  onNavigate?: () => void;
  onSignOut: () => void;
};
