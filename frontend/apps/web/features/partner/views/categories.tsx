import {DataTable, EmptyState, type Column, type RecordRow} from '@salon/ui';

const columns: Column[] = [
  {key: 'name', label: 'Category'},
  {key: 'description', label: 'Description'},
];

/** Read-only: the platform's service categories. Owners pick from these but do not change them. */
export function CategoriesView({rows}: {rows: RecordRow[]}) {
  return (
    <section className="ui-card">
      <DataTable columns={columns} rows={rows} empty={<EmptyState title="No categories" body="Service categories set by the platform will show here." />} caption="categories" />
    </section>
  );
}
