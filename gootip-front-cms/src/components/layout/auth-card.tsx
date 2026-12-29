import { type ReactNode, useId } from 'react';

type AuthCardProps = {
  title: string;
  description: string;
  announceChanges?: boolean;
  children?: ReactNode;
};

export const AuthCard = (props: AuthCardProps) => {
  const { title, description, announceChanges, children } = props;
  const titleId = useId();

  return (
    <section
      aria-labelledby={titleId}
      aria-live={announceChanges ? 'polite' : undefined}
      className="z-1 w-full max-w-sm rounded-2xl border border-border bg-background/88 p-6 shadow-[0_24px_60px_rgb(28_25_23/10%)] backdrop-blur-lg motion-safe:animate-auth-card-enter"
    >
      <header className="mb-4 flex flex-col items-center gap-1 text-center">
        <div
          aria-hidden="true"
          className="grid size-10 place-items-center self-start rounded-[0.65rem] bg-foreground font-bold text-background"
        >
          G
        </div>
        <h1 id={titleId} className="text-lg font-semibold">
          {title}
        </h1>
        <p className="text-sm text-muted-foreground">{description}</p>
      </header>
      {children}
    </section>
  );
};
