import { Plus } from 'lucide-react';
import { useNavigate } from 'react-router';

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

const categories = [
  { id: 'beverages', name: 'Beverages' },
  { id: 'snacks', name: 'Snacks' },
  { id: 'pantry', name: 'Pantry' },
];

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
        <CardFrame className="w-full border-border">
          <Table
            aria-label="Sample categories"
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
              {categories.map((category) => (
                <TableRow key={category.id}>
                  <TableCell className="font-medium">{category.name}</TableCell>
                  <TableCell className="text-right">
                    <TableRowActions
                      actions={['view', 'edit', 'delete']}
                      itemName={category.name}
                      onAction={() => {}}
                    />
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
            <TableFooter>
              <TableRow>
                <TableCell colSpan={2}>
                  <span className="font-semibold">Total</span>: {categories.length}
                </TableCell>
              </TableRow>
            </TableFooter>
          </Table>
        </CardFrame>
      </div>
    </>
  );
};
