import type { FieldValues, UseControllerProps } from 'react-hook-form';

import type { TextareaProps } from '@/components/ui/textarea';

export type RhfTextareaProps<T extends FieldValues> = UseControllerProps<T> &
  Omit<TextareaProps, 'defaultValue' | 'name' | 'onBlur' | 'onChange' | 'ref' | 'value'> & {
    label?: string;
    description?: string;
  };
