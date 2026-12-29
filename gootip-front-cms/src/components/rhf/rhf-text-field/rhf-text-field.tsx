import { Eye, EyeOff } from 'lucide-react';
import { useId, useState } from 'react';
import { type FieldValues, useController } from 'react-hook-form';

import type { RhfTextFieldProps } from '@/typings/components/rhf';
import { Field, FieldError, FieldLabel } from '@/components/ui/field';
import { Input } from '@/components/ui/input';

export const RhfTextField = <T extends FieldValues>(props: RhfTextFieldProps<T>) => {
  const {
    control,
    defaultValue,
    disabled,
    id,
    label,
    name,
    rules,
    shouldUnregister,
    showPasswordToggle = true,
    type = 'text',
    ...inputProps
  } = props;
  const generatedId = useId();
  const [isPasswordVisible, setIsPasswordVisible] = useState(false);

  const { field, fieldState } = useController({
    control,
    defaultValue,
    disabled,
    name,
    rules,
    shouldUnregister,
  });

  const canTogglePassword = type === 'password' && showPasswordToggle;
  const inputId = id ?? (canTogglePassword ? generatedId : undefined);
  const input = (
    <Input
      {...inputProps}
      {...field}
      id={inputId}
      type={canTogglePassword && isPasswordVisible ? 'text' : type}
      value={field.value ?? ''}
    />
  );

  return (
    <Field invalid={fieldState.invalid}>
      {label && (
        <FieldLabel className="gap-1">
          {label}
          {inputProps.required && (
            <span aria-hidden="true" className="text-destructive-foreground">
              *
            </span>
          )}
        </FieldLabel>
      )}
      {canTogglePassword ? (
        <div className="w-full **:data-[slot=input]:pe-10">
          {input}
          <button
            aria-controls={inputId}
            aria-label={isPasswordVisible ? 'Hide password' : 'Show password'}
            className="absolute inset-y-px inset-e-px grid w-9 cursor-pointer place-items-center rounded-md text-muted-foreground hover:bg-foreground/5 focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-ring disabled:cursor-default disabled:opacity-64"
            disabled={field.disabled}
            onClick={() => setIsPasswordVisible((visible) => !visible)}
            type="button"
          >
            {isPasswordVisible ? (
              <EyeOff aria-hidden="true" className="size-4" />
            ) : (
              <Eye aria-hidden="true" className="size-4" />
            )}
          </button>
        </div>
      ) : (
        input
      )}
      {fieldState.error?.message && <FieldError match>{fieldState.error.message}</FieldError>}
    </Field>
  );
};
