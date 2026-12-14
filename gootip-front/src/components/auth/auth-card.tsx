import type { ReactNode } from 'react';

import { SocialButtons } from '@/components/auth/social-buttons';
import {
  Card,
  CardDescription,
  CardFooter,
  CardHeader,
  CardPanel,
  CardTitle,
} from '@/components/ui/card';
import { Separator } from '@/components/ui/separator';

type AuthCardProps = {
  children: ReactNode;
  description: string;
  footer: ReactNode;
  title: string;
};

export const AuthCard = (props: AuthCardProps) => {
  const { children, description, footer, title } = props;

  return (
    <Card className="w-full max-w-sm shadow-xl shadow-neutral-900/[0.06] ring-1 ring-black/[0.04] backdrop-blur animate-card-enter">
      <CardHeader className="items-center text-center">
        <div
          aria-hidden="true"
          className="flex size-10 items-center justify-center rounded-lg bg-primary font-semibold text-primary-foreground"
        >
          G
        </div>
        <CardTitle>{title}</CardTitle>
        <CardDescription>{description}</CardDescription>
      </CardHeader>
      <CardPanel>
        {children}
        <div className="flex items-center gap-2 py-4">
          <Separator className="flex-1" />
          <span className="text-xs text-muted-foreground">Or</span>
          <Separator className="flex-1" />
        </div>
        <SocialButtons />
      </CardPanel>
      <CardFooter className="justify-center">
        <p className="text-sm text-muted-foreground">{footer}</p>
      </CardFooter>
    </Card>
  );
};
