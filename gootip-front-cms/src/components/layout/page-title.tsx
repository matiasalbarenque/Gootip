import type { PageTitleProps } from '@/typings/components/layout/page-title';

export const PageTitle = (props: PageTitleProps) => {
  const { title } = props;

  return <h1 className="mb-6 text-[1.475rem] font-semibold tracking-tight">{title}</h1>;
};
