import type { FieldValues, UseControllerProps } from 'react-hook-form';

import type { InputProps } from '@/components/ui/input';

export type RhfTextFieldProps<T extends FieldValues> = UseControllerProps<T> &
  InputProps & {
    label?: string;
    showPasswordToggle?: boolean;
  };
