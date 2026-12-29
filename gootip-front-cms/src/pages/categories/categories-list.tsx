import { Plus } from 'lucide-react';
import { useNavigate } from 'react-router';

import type { Category, CategoryPage, CategorySort } from '@/services/categories';
import type { TableColumn, TableLoadOptions } from '@/typings/components/table';
import { PageTitle } from '@/components/layout/page-title';
import { Table } from '@/components/table';
import { TableRowActions } from '@/components/table-row-actions';
import { Button } from '@/components/ui/button';
import { listCategories } from '@/services/categories';

const columns: readonly TableColumn<Category, CategorySort['sortBy']>[] = [
  {
    key: 'name',
    label: 'Name',
    headerClassName: 'w-[32%]',
    cellClassName: 'whitespace-normal font-medium wrap-break-word',
    renderCell: (item) => item.name,
  },
  {
    key: 'description',
    label: 'Description',
    cellClassName: 'text-muted-foreground',
    renderCell: (item) =>
      item.description && (
        <span className="block truncate" title={item.description}>
          {item.description}
        </span>
      ),
  },
];

const loadCategories = async (
  options: TableLoadOptions<CategorySort['sortBy']>,
): Promise<CategoryPage> => {
  const result = await listCategories(options);
  return result;
};

export const CategoriesList = () => {
  const navigate = useNavigate();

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
        <Table
          columns={columns}
          getRowLabel={(item) => item.name}
          initialSort={{ sortBy: 'name', sortOrder: 'asc' }}
          label="Categories"
          loadPage={loadCategories}
          renderRowActions={(item) => (
            <TableRowActions
              actions={['edit']}
              itemName={item.name}
              onAction={(action) => navigate(`/categories/${action}/${item.id}`)}
            />
          )}
        />
      </div>
    </>
  );
};
