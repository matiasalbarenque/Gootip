import { ChevronDown, ChevronUp, CircleAlert, Plus } from 'lucide-react';
import { useEffect, useState } from 'react';
import { useNavigate } from 'react-router';

import type { CategoryPage, CategorySort } from '@/services/categories';
import type { CategoriesListProps } from '@/typings/pages/categories/categories-list';
import noDataIllustration from '@/assets/no-data.svg';
import { PageTitle } from '@/components/layout/page-title';
import { TableRowActions } from '@/components/table-row-actions';
import { Alert, AlertAction, AlertTitle } from '@/components/ui/alert';
import { Button } from '@/components/ui/button';
import { Checkbox } from '@/components/ui/checkbox';
import { Frame, FrameFooter } from '@/components/ui/frame';
import {
  Select,
  SelectItem,
  SelectPopup,
  SelectTrigger,
  SelectValue,
} from '@/components/ui/select';
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from '@/components/ui/table';
import { listCategories } from '@/services/categories';

const pageSize = 10;
const columns = [
  { key: 'name', label: 'Name', className: 'w-[32%]' },
  { key: 'description', label: 'Description', className: '' },
] as const;

export const CategoriesList = (props: CategoriesListProps) => {
  const { enableMultiSelect = false } = props;
  const navigate = useNavigate();
  const [page, setPage] = useState(1);
  const [result, setResult] = useState<CategoryPage | null>(null);
  const [isLoading, setIsLoading] = useState(true);
  const [hasError, setHasError] = useState(false);
  const [attempt, setAttempt] = useState(0);
  const [sort, setSort] = useState<CategorySort>({ sortBy: 'name', sortOrder: 'asc' });
  const [selectedIds, setSelectedIds] = useState<string[]>([]);

  useEffect(() => {
    const controller = new AbortController();
    void listCategories({
      page,
      limit: pageSize,
      signal: controller.signal,
      ...sort,
    })
      .then((categories) => {
        if (controller.signal.aborted) return;
        const lastPage = Math.max(1, categories.meta.totalPages);
        if (page > lastPage) {
          setPage(lastPage);
          return;
        }
        categories.data = [];
        setResult(categories);
        setIsLoading(false);
      })
      .catch(() => {
        if (controller.signal.aborted) return;
        setResult(null);
        setIsLoading(false);
        setHasError(true);
      });
    return () => controller.abort();
  }, [attempt, page, sort]);

  const changePage = (nextPage: number) => {
    if (nextPage === page) return;
    setIsLoading(true);
    setSelectedIds([]);
    setPage(nextPage);
  };

  const changeSort = (sortBy: CategorySort['sortBy']) => {
    setIsLoading(true);
    setSelectedIds([]);
    setPage(1);
    setSort({
      sortBy,
      sortOrder: sort.sortBy === sortBy && sort.sortOrder === 'asc' ? 'desc' : 'asc',
    });
  };

  const total = result?.meta.total ?? 0;
  const hasData = Boolean(result?.data.length);
  const allRowsSelected = selectedIds.length > 0 && selectedIds.length === result?.data.length;
  const pageCount = Math.min(result?.meta.totalPages ?? 0, 10_000);
  const ranges = Array.from({ length: pageCount }, (_, index) => ({
    label: `${index * pageSize + 1}-${Math.min((index + 1) * pageSize, total)}`,
    value: index + 1,
  }));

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
          <Alert variant="error">
            <CircleAlert aria-hidden="true" />
            <AlertTitle>Categories could not be loaded.</AlertTitle>
            <AlertAction>
              <Button
                onClick={() => {
                  setHasError(false);
                  setIsLoading(true);
                  setAttempt((current) => current + 1);
                }}
                size="xs"
              >
                Retry
              </Button>
            </AlertAction>
          </Alert>
        )}
        {!result && isLoading && <p role="status">Loading categories…</p>}
        {result && (
          <Frame aria-busy={isLoading} className="w-full">
            <Table
              aria-label="Categories"
              className="min-w-96 table-fixed [--card:var(--color-card)] [&_tr]:border-border"
              variant="card"
            >
              <TableHeader>
                <TableRow>
                  {enableMultiSelect && (
                    <TableHead className="w-10!" scope="col">
                      <Checkbox
                        aria-label="Select all categories on this page"
                        checked={allRowsSelected}
                        disabled={isLoading || !hasData}
                        indeterminate={selectedIds.length > 0 && !allRowsSelected}
                        onCheckedChange={(checked) =>
                          setSelectedIds(checked ? result.data.map(({ id }) => id) : [])
                        }
                      />
                    </TableHead>
                  )}
                  {columns.map(({ key, label, className }) => {
                    const order = hasData && sort.sortBy === key ? sort.sortOrder : undefined;
                    const SortIcon = order === 'asc' ? ChevronUp : ChevronDown;
                    return (
                      <TableHead
                        aria-sort={order && (order === 'asc' ? 'ascending' : 'descending')}
                        className={className}
                        key={key}
                        scope="col"
                      >
                        <button
                          className="flex size-full items-center justify-between gap-2 text-left focus-visible:outline-2 focus-visible:outline-ring enabled:cursor-pointer disabled:opacity-60"
                          disabled={!hasData}
                          onClick={() => changeSort(key)}
                          type="button"
                        >
                          {label}
                          {order && <SortIcon aria-hidden="true" className="size-4 shrink-0" />}
                        </button>
                      </TableHead>
                    );
                  })}
                  <TableHead className="w-24" scope="col">
                    <span className="sr-only">Actions</span>
                  </TableHead>
                </TableRow>
              </TableHeader>
              <TableBody className="[&_td]:border-border">
                {!hasData && (
                  <TableRow>
                    <TableCell
                      className="p-0"
                      colSpan={columns.length + (enableMultiSelect ? 2 : 1)}
                    >
                      <div
                        className="flex min-h-56 flex-col items-center justify-center gap-3 text-muted-foreground"
                        role="status"
                      >
                        <img alt="" className="h-[4.4rem] w-auto" src={noDataIllustration} />
                        <span className="font-medium">No data</span>
                      </div>
                    </TableCell>
                  </TableRow>
                )}
                {result.data.map((category) => (
                  <TableRow
                    data-state={
                      enableMultiSelect && selectedIds.includes(category.id)
                        ? 'selected'
                        : undefined
                    }
                    key={category.id}
                  >
                    {enableMultiSelect && (
                      <TableCell>
                        <Checkbox
                          aria-label={`Select ${category.name}`}
                          checked={selectedIds.includes(category.id)}
                          disabled={isLoading}
                          onCheckedChange={(checked) =>
                            setSelectedIds((ids) =>
                              checked
                                ? [...ids, category.id]
                                : ids.filter((id) => id !== category.id),
                            )
                          }
                        />
                      </TableCell>
                    )}
                    <TableCell className="whitespace-normal font-medium wrap-break-word">
                      {category.name}
                    </TableCell>
                    <TableCell className="text-muted-foreground">
                      {category.description && (
                        <span className="block truncate" title={category.description}>
                          {category.description}
                        </span>
                      )}
                    </TableCell>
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
            </Table>
            <FrameFooter className="flex flex-wrap items-center justify-between gap-2 p-2">
              <div className="flex items-center gap-2 text-sm text-muted-foreground">
                {pageCount > 0 && (
                  <>
                    <span>Viewing</span>
                    <Select
                      disabled={!hasData}
                      items={ranges}
                      onValueChange={(nextPage) => {
                        if (nextPage !== null) changePage(nextPage);
                      }}
                      value={page}
                    >
                      <SelectTrigger
                        aria-label="Select result range"
                        className="w-fit min-w-0"
                        size="sm"
                      >
                        <SelectValue />
                      </SelectTrigger>
                      <SelectPopup>
                        {ranges.map(({ label, value }) => (
                          <SelectItem key={value} value={value}>
                            {label}
                          </SelectItem>
                        ))}
                      </SelectPopup>
                    </Select>
                    <span>of</span>
                  </>
                )}
                <span>
                  <strong className="font-medium text-foreground">{total}</strong> results
                </span>
              </div>
              <nav aria-label="Category pagination" className="flex gap-1">
                <Button
                  disabled={!hasData || page === 1}
                  onClick={() => changePage(page - 1)}
                  size="sm"
                  variant="outline"
                >
                  Previous
                </Button>
                <Button
                  disabled={!hasData || page >= pageCount}
                  onClick={() => changePage(page + 1)}
                  size="sm"
                  variant="outline"
                >
                  Next
                </Button>
              </nav>
            </FrameFooter>
          </Frame>
        )}
      </div>
    </>
  );
};
