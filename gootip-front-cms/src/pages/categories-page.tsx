import { Pencil, Plus } from 'lucide-react';

import { Button } from '@/components/ui/button';
import {
  Table,
  TableBody,
  TableCaption,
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

export const CategoriesPage = () => (
  <div className="flex flex-col items-start gap-4">
    <Button disabled variant="default">
      <Plus aria-hidden="true" />
      New
    </Button>
    <Table className="[--card:var(--color-card)] [&_tr]:border-black/8" variant="card">
      <TableCaption>Sample categories</TableCaption>
      <TableHeader>
        <TableRow>
          <TableHead scope="col">Name</TableHead>
          <TableHead className="w-px text-right" scope="col">
            Actions
          </TableHead>
        </TableRow>
      </TableHeader>
      <TableBody className="[&_td]:border-input">
        {categories.map((category) => (
          <TableRow key={category.id}>
            <TableCell className="font-medium">{category.name}</TableCell>
            <TableCell className="text-right">
              <button
                aria-label={`Edit ${category.name}`}
                className="inline-grid size-8 place-items-center rounded-md text-muted-foreground disabled:cursor-not-allowed"
                disabled
                type="button"
              >
                <Pencil aria-hidden="true" className="size-4" />
              </button>
            </TableCell>
          </TableRow>
        ))}
      </TableBody>
      <TableFooter className="bg-stone-50">
        <TableRow>
          <TableCell>Total categories</TableCell>
          <TableCell className="text-right">{categories.length}</TableCell>
        </TableRow>
      </TableFooter>
    </Table>
  </div>
);
