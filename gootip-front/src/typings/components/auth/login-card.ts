import type { SubmitEventHandler } from 'react';
import type { UseFormReturn } from 'react-hook-form';

import type { LoginFormValues } from '@/typings/modules/log-in';

export type LoginCardProps = {
  accessDenied: boolean;
  sessionExpired?: boolean;
  signOutFailed?: boolean;
  form: UseFormReturn<LoginFormValues>;
  onSubmit: SubmitEventHandler<HTMLFormElement>;
};
