import type { FieldValues } from 'react-hook-form';
import { useController } from 'react-hook-form';

import type { RhfCheckboxProps } from '@/typings/components/rhf/rhf-checkbox';
import { Checkbox } from '@/components/ui/checkbox';
import { Label } from '@/components/ui/label';

export const RhfCheckbox = <T extends FieldValues>(props: RhfCheckboxProps<T>) => {
  const { control, defaultValue, disabled, name, rules, shouldUnregister, ...rest } = props;

  const { field } = useController({
    control,
    defaultValue,
    disabled,
    name,
    rules,
    shouldUnregister,
  });

  const values: string[] = field.value ?? [];

  const onChecked = (checked: boolean, value: string) => {
    field.onChange(checked ? [...values, value] : values.filter((selected) => selected !== value));
  };

  return (
    <div className="flex flex-col gap-2">
      {rest.options.map((option) => {
        const checked = values.includes(option.value);
        return (
          <Label key={option.value} className="cursor-pointer">
            <Checkbox
              checked={checked}
              inputRef={field.ref}
              name={field.name}
              onBlur={field.onBlur}
              onCheckedChange={(checked) => onChecked(checked, option.value)}
            />
            <span>{option.label}</span>
          </Label>
        );
      })}
    </div>
  );
};
