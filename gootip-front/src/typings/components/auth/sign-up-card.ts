import type { SubmitEventHandler } from 'react';
import type { UseFormReturn } from 'react-hook-form';

import type { SignUpFormValues } from '@/typings/modules/sign-up';

export type SignUpCardProps = {
  form: UseFormReturn<SignUpFormValues>;
  onSubmit: SubmitEventHandler<HTMLFormElement>;
};
