import type { FieldValues, UseControllerProps } from 'react-hook-form';

export type RhfCheckboxProps<T extends FieldValues> = UseControllerProps<T> & {
  options: CheckboxOptionProps[];
};

export type CheckboxOptionProps = {
  disabled?: boolean;
  label: string;
  value: string;
};
