import { Eye, Pencil, X } from 'lucide-react';

import type { TableRowActionsProps } from '@/typings/components/table-row-actions';
import { Button } from '@/components/ui/button';
import { Group, GroupSeparator } from '@/components/ui/group';
import { Tooltip, TooltipPopup, TooltipProvider, TooltipTrigger } from '@/components/ui/tooltip';

export const TableRowActions = (props: TableRowActionsProps) => {
  const { actions = [], itemName, onAction } = props;
  const showView = actions.includes('view');
  const showEdit = actions.includes('edit');
  const showDelete = actions.includes('delete');

  return (
    <TooltipProvider delay={75}>
      <Group aria-label={`Actions for ${itemName}`} className="ms-auto">
        {showView && (
          <Tooltip>
            <TooltipTrigger
              data-slot="button"
              render={
                <Button
                  aria-label={`View ${itemName}`}
                  className="bg-popover! hover:bg-accent!"
                  onClick={() => onAction('view')}
                  size="icon-sm"
                  variant="outline"
                />
              }
            >
              <Eye aria-hidden="true" />
            </TooltipTrigger>
            <TooltipPopup className="border-border" side="bottom">
              View
            </TooltipPopup>
          </Tooltip>
        )}
        {showEdit && (
          <>
            {showView && <GroupSeparator />}
            <Tooltip>
              <TooltipTrigger
                data-slot="button"
                render={
                  <Button
                    aria-label={`Edit ${itemName}`}
                    className="bg-popover! hover:bg-accent!"
                    onClick={() => onAction('edit')}
                    size="icon-sm"
                    variant="outline"
                  />
                }
              >
                <Pencil aria-hidden="true" className="size-4 sm:size-3.5" />
              </TooltipTrigger>
              <TooltipPopup className="border-border" side="bottom">
                Edit
              </TooltipPopup>
            </Tooltip>
          </>
        )}
        {showDelete && (
          <>
            {(showView || showEdit) && <GroupSeparator />}
            <Tooltip>
              <TooltipTrigger
                data-slot="button"
                render={
                  <Button
                    aria-label={`Delete ${itemName}`}
                    className="bg-popover! hover:border-destructive! hover:bg-destructive! hover:text-white"
                    onClick={() => onAction('delete')}
                    size="icon-sm"
                    variant="destructive-outline"
                  />
                }
              >
                <X aria-hidden="true" />
              </TooltipTrigger>
              <TooltipPopup className="border-border" side="bottom">
                Delete
              </TooltipPopup>
            </Tooltip>
          </>
        )}
      </Group>
    </TooltipProvider>
  );
};
