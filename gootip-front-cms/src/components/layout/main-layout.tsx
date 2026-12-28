import type { MainLayoutProps } from '@/typings/components/layout/main-layout';

export const MainLayout = (props: MainLayoutProps) => {
  const { sidebar, toolbar, children } = props;

  return (
    <div className="flex min-h-screen bg-surface">
      {sidebar}
      <div className="flex min-w-0 flex-1 flex-col">
        <header className="border-b border-border bg-background px-5 py-3">{toolbar}</header>
        <main className="min-h-0 flex-1 bg-[#fdfdfd] p-5 dark:bg-background">{children}</main>
      </div>
    </div>
  );
};
