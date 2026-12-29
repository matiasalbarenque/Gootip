import { type FieldValues, useController } from 'react-hook-form';

import type { RhfTextareaProps } from '@/typings/components/rhf';
import { Field, FieldDescription, FieldError, FieldLabel } from '@/components/ui/field';
import { Textarea } from '@/components/ui/textarea';

export const RhfTextarea = <T extends FieldValues>(props: RhfTextareaProps<T>) => {
  const {
    control,
    defaultValue,
    description,
    disabled,
    label,
    name,
    rules,
    shouldUnregister,
    ...textareaProps
  } = props;

  const { field, fieldState } = useController({
    control,
    defaultValue,
    disabled,
    name,
    rules,
    shouldUnregister,
  });

  return (
    <Field disabled={field.disabled} invalid={fieldState.invalid}>
      {label && (
        <FieldLabel>
          {label}
          {textareaProps.required && (
            <span aria-hidden="true" className="text-destructive-foreground">
              *
            </span>
          )}
        </FieldLabel>
      )}
      <Textarea {...textareaProps} {...field} value={field.value ?? ''} />
      {description && <FieldDescription>{description}</FieldDescription>}
      {fieldState.error?.message && <FieldError match>{fieldState.error.message}</FieldError>}
    </Field>
  );
};
