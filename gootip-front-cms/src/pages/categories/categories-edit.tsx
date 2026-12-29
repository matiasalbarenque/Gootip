import { zodResolver } from '@hookform/resolvers/zod';
import { Save, X } from 'lucide-react';
import { useEffect, useRef, useState } from 'react';
import { useForm } from 'react-hook-form';
import { useNavigate, useParams } from 'react-router';

import type { Category } from '@/services/categories';
import type { CategoryFormValues } from '@/typings/pages/categories/categories-edit';
import { PageTitle } from '@/components/layout/page-title';
import { RhfTextField } from '@/components/rhf/rhf-text-field';
import { RhfTextarea } from '@/components/rhf/rhf-textarea';
import { Button } from '@/components/ui/button';
import { CoreRequestError } from '@/services/api-client';
import { createCategory, getCategory, updateCategory } from '@/services/categories';

import { categoryEditSchema } from './categories-edit-schema';

const emptyCategoryForm: CategoryFormValues = { name: '', description: '' };

export const CategoriesEdit = () => {
  const navigate = useNavigate();
  const categoryId = useParams().categoryId?.toLowerCase();
  const [category, setCategory] = useState<Category | null>(null);
  const [loadFailed, setLoadFailed] = useState(false);
  const [saveError, setSaveError] = useState<string | null>(null);
  const requestController = useRef<AbortController | null>(null);
  const {
    control,
    formState: { isSubmitting, isValid },
    handleSubmit,
    reset,
  } = useForm<CategoryFormValues>({
    defaultValues: emptyCategoryForm,
    mode: 'onChange',
    resolver: zodResolver(categoryEditSchema),
  });

  useEffect(() => {
    const controller = new AbortController();
    requestController.current = controller;
    setCategory(null);
    setLoadFailed(false);
    setSaveError(null);
    reset(emptyCategoryForm);

    if (categoryId) {
      void getCategory(categoryId, controller.signal)
        .then((loadedCategory) => {
          if (controller.signal.aborted) return;
          reset({ name: loadedCategory.name, description: loadedCategory.description ?? '' });
          setCategory(loadedCategory);
        })
        .catch(() => {
          if (!controller.signal.aborted) setLoadFailed(true);
        });
    }

    return () => controller.abort();
  }, [categoryId, reset]);

  const submitHandler = handleSubmit(async (values) => {
    const signal = requestController.current?.signal;
    const payload = { ...values, description: values.description || null };
    setSaveError(null);
    try {
      if (categoryId) await updateCategory(categoryId, payload, signal);
      else await createCategory(payload, signal);
      if (!signal?.aborted) void navigate('/categories');
    } catch (error) {
      if (signal?.aborted) return;
      setSaveError(
        error instanceof CoreRequestError
          ? error.message
          : 'The save could not be confirmed. Check the category list before trying again.',
      );
    }
  });

  const backToList = () => navigate('/categories');
  const title = categoryId ? 'Edit category' : 'New category';

  if (categoryId && category?.id !== categoryId) {
    return (
      <>
        <PageTitle title={title} />
        {loadFailed ? (
          <div className="flex items-center gap-3">
            <p role="alert">The category could not be loaded.</p>
            <Button onClick={backToList} variant="outline">
              Back to categories
            </Button>
          </div>
        ) : (
          <p role="status">Loading category…</p>
        )}
      </>
    );
  }

  return (
    <>
      <PageTitle title={title} />
      <form className="flex max-w-xl flex-col gap-4" onSubmit={submitHandler}>
        <RhfTextField
          autoComplete="off"
          className="w-[70%]"
          control={control}
          id="category-name"
          label="Category"
          maxLength={120}
          name="name"
          required
          readOnly={isSubmitting}
        />
        <RhfTextarea
          control={control}
          id="category-description"
          label="Description"
          maxLength={5000}
          name="description"
          readOnly={isSubmitting}
          rows={4}
        />
        {saveError && (
          <p className="text-destructive-foreground" role="alert">
            {saveError}
          </p>
        )}
        <div className="mt-4 flex gap-3">
          <Button disabled={!isValid || isSubmitting} type="submit">
            <Save aria-hidden="true" />
            {isSubmitting ? 'Saving…' : 'Save'}
          </Button>
          <Button disabled={isSubmitting} onClick={backToList} type="button" variant="outline">
            <X aria-hidden="true" />
            Cancel
          </Button>
        </div>
      </form>
    </>
  );
};
