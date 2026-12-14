import {
  type FieldValues,
  type UseControllerProps,
  type UseControllerReturn,
  useController,
} from 'react-hook-form';

import type { RhfTextFieldProps } from '@/typings/components/rhf';
import { Field, FieldError, FieldLabel } from '@/components/ui/field';
import { Input } from '@/components/ui/input';

export const RhfTextField = <T extends FieldValues>(props: RhfTextFieldProps<T>) => {
  const { control, defaultValue, disabled, name, rules, shouldUnregister, ...inputProps } = props;

  const controller = useController({
    control,
    defaultValue,
    disabled,
    name,
    rules,
    shouldUnregister,
  });

  return renderTextField(controller, inputProps);
};

const renderTextField = <T extends FieldValues>(
  { field, fieldState }: UseControllerReturn<T>,
  { label, ...inputProps }: Omit<RhfTextFieldProps<T>, keyof UseControllerProps<T>>,
) => (
  <Field invalid={fieldState.invalid}>
    {label && (
      <FieldLabel>
        {label}
        {inputProps.required && (
          <span aria-hidden="true" className="text-destructive-foreground">
            *
          </span>
        )}
      </FieldLabel>
    )}
    <Input {...inputProps} {...field} value={field.value ?? ''} />
    {fieldState.error?.message && <FieldError match>{fieldState.error.message}</FieldError>}
  </Field>
);
