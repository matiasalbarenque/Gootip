import { zodResolver } from '@hookform/resolvers/zod';
import { Save, X } from 'lucide-react';
import { useForm } from 'react-hook-form';
import { useNavigate } from 'react-router';

import type { CategoryFormValues } from '@/typings/pages/categories/categories-edit';
import { PageTitle } from '@/components/layout/page-title';
import { RhfTextField } from '@/components/rhf/rhf-text-field';
import { Button } from '@/components/ui/button';

import { categoryEditSchema } from './categories-edit-schema';

export const CategoriesEdit = () => {
  const navigate = useNavigate();
  const {
    control,
    formState: { isValid },
    handleSubmit,
  } = useForm<CategoryFormValues>({
    defaultValues: { name: '' },
    mode: 'onChange',
    resolver: zodResolver(categoryEditSchema),
  });

  const saveCategory = handleSubmit(() => {});

  return (
    <>
      <PageTitle title="Categories - Edit" />
      <form className="flex max-w-xl flex-col gap-4" onSubmit={saveCategory}>
        <RhfTextField
          autoComplete="off"
          className="w-[70%]"
          control={control}
          id="category-name"
          label="Category"
          name="name"
          required
          type="text"
        />
        <div className="mt-4 flex gap-3">
          <Button disabled={!isValid} type="submit">
            <Save aria-hidden="true" />
            Save
          </Button>
          <Button onClick={() => navigate('/categories')} type="button" variant="outline">
            <X aria-hidden="true" />
            Cancel
          </Button>
        </div>
      </form>
    </>
  );
};
