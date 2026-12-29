import type { ReactNode } from 'react';

export type TableSort<SortKey extends string> = {
  sortBy: SortKey;
  sortOrder: 'asc' | 'desc';
};

export type TableLoadOptions<SortKey extends string> = TableSort<SortKey> & {
  page: number;
  limit: number;
  signal: AbortSignal;
};

export type TablePage<Row> = {
  data: Row[];
  meta: {
    total: number;
    totalPages: number;
  };
};

export type TableColumn<Row, SortKey extends string> = {
  key: SortKey;
  label: string;
  headerClassName?: string;
  cellClassName?: string;
  renderCell: (row: Row) => ReactNode;
};

export type TableProps<Row, SortKey extends string> = {
  label: string;
  columns: readonly TableColumn<Row, SortKey>[];
  initialSort: TableSort<SortKey>;
  pageSize?: number;
  maxPage?: number;
  loadPage: (options: TableLoadOptions<SortKey>) => Promise<TablePage<Row>>;
  loadingMessage?: string;
  loadErrorMessage?: string;
  enableMultiSelect?: boolean;
  getRowLabel: (row: Row) => string;
  renderRowActions?: (row: Row) => ReactNode;
};
