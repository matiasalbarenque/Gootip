import { ChevronDown, ChevronUp, CircleAlert } from 'lucide-react';
import { useEffect, useState } from 'react';

import type { TablePage, TableProps, TableSort } from '@/typings/components/table';
import noDataIllustration from '@/assets/no-data.svg';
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
  Table as TablePrimitive,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from '@/components/ui/table';

export const Table = <Row extends { id: string }, SortKey extends string>(
  props: TableProps<Row, SortKey>,
) => {
  const {
    label,
    columns,
    initialSort,
    pageSize = 10,
    maxPage = 1000,
    loadPage,
    loadingMessage = 'Loading data...',
    loadErrorMessage = 'Data could not be loaded.',
    getRowLabel,
    renderRowActions,
    enableMultiSelect = false,
  } = props;
  const [page, setPage] = useState(1);
  const [result, setResult] = useState<TablePage<Row> | null>(null);
  const [isLoading, setIsLoading] = useState(true);
  const [hasError, setHasError] = useState(false);
  const [attempt, setAttempt] = useState(0);
  const [sort, setSort] = useState<TableSort<SortKey>>(initialSort);
  const [selectedIds, setSelectedIds] = useState<string[]>([]);

  useEffect(() => {
    const controller = new AbortController();
    void loadPage({
      page,
      limit: pageSize,
      signal: controller.signal,
      ...sort,
    })
      .then((resultPage) => {
        if (controller.signal.aborted) return;
        const lastPage = Math.max(1, Math.min(resultPage.meta.totalPages, maxPage));
        if (page > lastPage) {
          setPage(lastPage);
          return;
        }
        setResult(resultPage);
        setIsLoading(false);
      })
      .catch(() => {
        if (controller.signal.aborted) return;
        setResult(null);
        setIsLoading(false);
        setHasError(true);
      });
    return () => controller.abort();
  }, [attempt, loadPage, maxPage, page, pageSize, sort]);

  const changePage = (nextPage: number) => {
    if (nextPage === page) return;
    setIsLoading(true);
    setSelectedIds([]);
    setPage(nextPage);
  };

  const changeSort = (sortBy: SortKey) => {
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
  const pageCount = Math.min(result?.meta.totalPages ?? 0, maxPage);
  const ranges = Array.from({ length: pageCount }, (_, index) => ({
    label: `${index * pageSize + 1}-${Math.min((index + 1) * pageSize, total)}`,
    value: index + 1,
  }));

  return (
    <>
      {hasError && (
        <Alert variant="error">
          <CircleAlert aria-hidden="true" />
          <AlertTitle>{loadErrorMessage}</AlertTitle>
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
      {!result && isLoading && <p role="status">{loadingMessage}</p>}
      {result && (
        <Frame aria-busy={isLoading} className="w-full">
          <TablePrimitive
            aria-label={label}
            className="min-w-96 table-fixed [--card:var(--color-card)] [&_tr]:border-border"
            variant="card"
          >
            <TableHeader>
              <TableRow>
                {enableMultiSelect && (
                  <TableHead className="w-10!" scope="col">
                    <Checkbox
                      aria-label="Select all rows on this page"
                      checked={allRowsSelected}
                      disabled={isLoading || !hasData}
                      indeterminate={selectedIds.length > 0 && !allRowsSelected}
                      onCheckedChange={(checked) =>
                        setSelectedIds(checked ? result.data.map(({ id }) => id) : [])
                      }
                    />
                  </TableHead>
                )}
                {columns.map(({ key, label, headerClassName }) => {
                  const order = hasData && sort.sortBy === key ? sort.sortOrder : undefined;
                  const SortIcon = order === 'asc' ? ChevronUp : ChevronDown;
                  return (
                    <TableHead
                      aria-sort={order && (order === 'asc' ? 'ascending' : 'descending')}
                      className={headerClassName}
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
                {renderRowActions && (
                  <TableHead className="w-24" scope="col">
                    <span className="sr-only">Actions</span>
                  </TableHead>
                )}
              </TableRow>
            </TableHeader>
            <TableBody className="[&_td]:border-border">
              {!hasData && (
                <TableRow>
                  <TableCell
                    className="p-0"
                    colSpan={
                      columns.length + Number(enableMultiSelect) + Number(Boolean(renderRowActions))
                    }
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
              {result.data.map((row) => (
                <TableRow
                  data-state={
                    enableMultiSelect && selectedIds.includes(row.id) ? 'selected' : undefined
                  }
                  key={row.id}
                >
                  {enableMultiSelect && (
                    <TableCell>
                      <Checkbox
                        aria-label={`Select ${getRowLabel(row)}`}
                        checked={selectedIds.includes(row.id)}
                        disabled={isLoading}
                        onCheckedChange={(checked) =>
                          setSelectedIds((ids) =>
                            checked ? [...ids, row.id] : ids.filter((id) => id !== row.id),
                          )
                        }
                      />
                    </TableCell>
                  )}
                  {columns.map(({ key, cellClassName, renderCell }) => (
                    <TableCell className={cellClassName} key={key}>
                      {renderCell(row)}
                    </TableCell>
                  ))}
                  {renderRowActions && (
                    <TableCell className="text-right">{renderRowActions(row)}</TableCell>
                  )}
                </TableRow>
              ))}
            </TableBody>
          </TablePrimitive>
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
            <nav aria-label={`${label} pagination`} className="flex gap-1">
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
    </>
  );
};
