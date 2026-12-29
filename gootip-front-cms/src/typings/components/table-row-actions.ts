export type TableRowAction = 'view' | 'edit' | 'delete';

export type TableRowActionsProps = {
  actions?: ReadonlyArray<TableRowAction>;
  itemName: string;
  onAction: (action: TableRowAction) => void;
};
