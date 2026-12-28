import { Plus } from 'lucide-react';
import { useEffect, useState } from 'react';
import { useNavigate } from 'react-router';

import type { CategoryPage } from '@/services/categories';
import { PageTitle } from '@/components/layout/page-title';
import { TableRowActions } from '@/components/table-row-actions';
import { Button } from '@/components/ui/button';
import { CardFrame } from '@/components/ui/card';
import {
  Table,
  TableBody,
  TableCell,
  TableFooter,
  TableHead,
  TableHeader,
  TableRow,
} from '@/components/ui/table';
import { listCategories } from '@/services/categories';

export const CategoriesList = () => {
  const navigate = useNavigate();
  const [page, setPage] = useState(1);
  const [result, setResult] = useState<CategoryPage | null>(null);
  const [hasError, setHasError] = useState(false);
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    const controller = new AbortController();
    void listCategories({ page, limit: 10, signal: controller.signal })
      .then((categories) => {
        if (!controller.signal.aborted) setResult(categories);
      })
      .catch(() => {
        if (!controller.signal.aborted) setHasError(true);
      });
    return () => controller.abort();
  }, [attempt, page]);

  const changePage = (nextPage: number) => {
    setResult(null);
    setPage(nextPage);
  };

  return (
    <>
      <PageTitle title="Categories" />
      <div className="flex flex-col items-start gap-4">
        <Button
          className="rounded-full border-stone-900 bg-stone-900 text-white shadow-stone-900/24 hover:bg-stone-800 data-pressed:bg-stone-800 dark:border-foreground dark:bg-foreground dark:text-background dark:shadow-black/24 dark:hover:bg-foreground/90 dark:data-pressed:bg-foreground/90"
          onClick={() => navigate('/categories/edit')}
          variant="default"
        >
          <Plus aria-hidden="true" />
          New item
        </Button>
        {hasError && (
          <div className="flex items-center gap-3">
            <p role="alert">Categories could not be loaded.</p>
            <Button
              onClick={() => {
                setHasError(false);
                setAttempt((current) => current + 1);
              }}
              variant="outline"
            >
              Retry
            </Button>
          </div>
        )}
        {!result && !hasError && <p role="status">Loading categories…</p>}
        {result && (
          <CardFrame className="w-full border-border">
            <Table
              aria-label="Categories"
              className="[--card:var(--color-card)] [&_tr]:border-border"
              variant="card"
            >
              <TableHeader>
                <TableRow>
                  <TableHead scope="col">Name</TableHead>
                  <TableHead className="w-px text-right" scope="col"></TableHead>
                </TableRow>
              </TableHeader>
              <TableBody className="[&_td]:border-border">
                {result.data.length === 0 && (
                  <TableRow>
                    <TableCell colSpan={2}>No categories on this page.</TableCell>
                  </TableRow>
                )}
                {result.data.map((category) => (
                  <TableRow key={category.id}>
                    <TableCell className="font-medium">{category.name}</TableCell>
                    <TableCell className="text-right">
                      <TableRowActions
                        actions={['view', 'edit']}
                        itemName={category.name}
                        onAction={(action) => navigate(`/categories/${category.id}/${action}`)}
                      />
                    </TableCell>
                  </TableRow>
                ))}
              </TableBody>
              <TableFooter>
                <TableRow>
                  <TableCell colSpan={2}>
                    <div className="flex flex-wrap items-center justify-between gap-3">
                      <span>
                        <span className="font-semibold">Total</span>: {result.meta.total}
                      </span>
                      {(page > 1 || result.meta.totalPages > 1) && (
                        <div className="flex items-center gap-2">
                          <Button
                            disabled={page === 1}
                            onClick={() => changePage(page - 1)}
                            size="sm"
                            variant="outline"
                          >
                            Previous
                          </Button>
                          <span>Page {page}</span>
                          <Button
                            disabled={page >= Math.min(result.meta.totalPages, 10_000)}
                            onClick={() => changePage(page + 1)}
                            size="sm"
                            variant="outline"
                          >
                            Next
                          </Button>
                        </div>
                      )}
                    </div>
                  </TableCell>
                </TableRow>
              </TableFooter>
            </Table>
          </CardFrame>
        )}
      </div>
    </>
  );
};
