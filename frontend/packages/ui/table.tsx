import type {ReactNode} from 'react';
import type {RecordRow} from './management';
export type {RecordRow};
/** `render` draws the cell; without it the raw value is written out. `align: 'right'` is for money and counts. */
export type Column = {key: string; label: string; align?: 'left' | 'right'; render?: (row: RecordRow) => ReactNode;
  /** Draws the heading in place of the label (a sort button); `sort` is announced on the header cell. */
  header?: ReactNode; sort?: 'ascending' | 'descending'};

const readable = (key: string) => key.replaceAll('_', ' ');
const cell = (row: RecordRow, column: Column) => (column.render ? column.render(row) : String(row.values[column.key] ?? '—'));

/**
 * The prototype's table. `className="records"` and `data-label` on every cell are load-bearing: responsive.css
 * reads them to turn the table into one card per record below 1024px, each value beside its column name.
 */
export function DataTable({columns, rows, empty = 'No records found.', caption}: {columns: Column[]; rows: RecordRow[]; empty?: ReactNode; caption?: string}) {
  if (rows.length === 0) return typeof empty === 'string' ? <p>{empty}</p> : <>{empty}</>;
  return <div className="ui-table-wrap overflow-x-auto">
    <table className="records ui-table w-full text-left text-sm">
      {caption && <caption className="ui-sr-only">{caption}</caption>}
      <thead><tr>{columns.map((c) => <th key={c.key} scope="col" aria-sort={c.sort} className={c.align === 'right' ? 'ui-table-right border-b p-3' : 'border-b p-3'}>{c.header ?? c.label}</th>)}</tr></thead>
      <tbody>{rows.map((row) => <tr key={row.id}>{columns.map((c) => <td key={c.key} data-label={c.label} className={c.align === 'right' ? 'ui-table-right border-b p-3' : 'border-b p-3'}>{cell(row, c)}</td>)}</tr>)}</tbody>
    </table>
  </div>;
}

/** The columns the owner and stylist portals have always shown: every key any row carries, in that order. */
export function RecordsTable({rows}: {rows: RecordRow[]}) {
  const columns = [...new Set(rows.flatMap((row) => Object.keys(row.values)))].map((key) => ({key, label: readable(key)}));
  return <DataTable columns={columns} rows={rows} />;
}
