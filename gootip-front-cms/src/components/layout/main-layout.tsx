import type { MainLayoutProps } from '@/typings/components/layout/main-layout';

export const MainLayout = (props: MainLayoutProps) => {
  const { sidebar, toolbar, children } = props;

  return (
    <div className="flex min-h-screen bg-[#fafaf9]">
      {sidebar}
      <div className="flex min-w-0 flex-1 flex-col">
        <header className="border-b border-black/8 bg-white px-5 py-3 sm:px-8">{toolbar}</header>
        <main className="min-h-0 flex-1 p-5">{children}</main>
      </div>
    </div>
  );
};
