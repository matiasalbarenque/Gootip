import type { ComponentProps, ReactNode } from 'react';

import { Button } from '@/components/ui/button';

type AuthFormProps = {
  children: ReactNode;
  error?: string;
  isSubmitting: boolean;
  onSubmit: ComponentProps<'form'>['onSubmit'];
};

export const AuthForm = (props: AuthFormProps) => {
  const { children, error, isSubmitting, onSubmit } = props;

  return (
    <form aria-busy={isSubmitting} onSubmit={onSubmit}>
      <fieldset className="flex min-w-0 flex-col gap-4" disabled={isSubmitting}>
        {children}
        {error && (
          <p className="text-sm text-destructive" role="alert">
            {error}
          </p>
        )}
        <Button className="w-full" size="lg" type="submit">
          {isSubmitting ? 'Continuing…' : 'Continue'}
        </Button>
      </fieldset>
    </form>
  );
};
