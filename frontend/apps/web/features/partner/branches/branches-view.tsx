import Link from 'next/link';
import {EmptyState} from '@salon/ui/empty';
import {istDate} from '@salon/ui/format';
import {DataTable, type Column} from '@salon/ui/table';
import {StatusBadge} from '@salon/ui/badge';
import list from '@salon/ui/list.module.css';
import {BranchAvatar} from './branch-avatar';
import {BranchRowActions} from './branch-actions';
import {PAGE_SIZE, listHref, type Branch, type BranchPage, type Filters} from './model';
import styles from './branches.module.css';

function FilterBar({filters, cities}: {filters: Filters; cities: BranchPage['cities']}) {
  return (
    <form method="get" action="/partner/branches" className={`${list.card} ${styles.filters}`} role="search">
      <label className={styles.field}>
        <span className={styles.label}>Search</span>
        <input type="search" name="search" maxLength={80} defaultValue={filters.search} placeholder="Branch name or User ID" className={styles.input} />
      </label>
      <label className={styles.field}>
        <span className={styles.label}>Location</span>
        <select name="city" defaultValue={filters.city} className={styles.input}>
          <option value="">All locations</option>
          {cities.map((city) => <option key={city.value} value={city.value}>{city.value} ({city.count})</option>)}
        </select>
      </label>
      <label className={styles.field}>
        <span className={styles.label}>Status</span>
        <select name="status" defaultValue={filters.status} className={styles.input}>
          <option value="">All statuses</option>
          <option value="active">Active</option>
          <option value="inactive">Inactive</option>
        </select>
      </label>
      <div className={styles.filterButtons}>
        <button type="submit" className="ui-btn ui-btn-primary">Apply</button>
        <Link href="/partner/branches" className="ui-btn ui-btn-outline">Reset</Link>
      </div>
    </form>
  );
}

function Pager({filters, total}: {filters: Filters; total: number}) {
  const pages = Math.max(1, Math.ceil(total / PAGE_SIZE));
  if (pages === 1) return null;
  const step = (page: number, label: string) => (page >= 1 && page <= pages ? <Link className="ui-btn ui-btn-outline" href={listHref(filters, page)}>{label}</Link> : null);
  return (
    <nav aria-label="Pages" className={list.pager}>
      <p>Page {filters.page} of {pages}, {total} branches</p>
      <div className={list.pages}>{step(filters.page - 1, 'Previous')}{step(filters.page + 1, 'Next')}</div>
    </nav>
  );
}

/** The owner's branches, or for a branch login the one it is. */
export function BranchesView({data, filters, canWrite, owner}: {data: BranchPage; filters: Filters; canWrite: boolean; owner: boolean}) {
  const columns: Column[] = [
    {key: 'name', label: 'Branch', render: (row) => {
      const {values} = row as Branch;
      return (
        <span className={styles.identity}>
          <BranchAvatar id={row.id} name={values.name} logo={values.logo_upload_id} />
          <span>{values.name}{values.is_main && <small>Main branch</small>}</span>
        </span>
      );
    }},
    {key: 'city', label: 'Location', render: (row) => [row.values.city, row.values.state].filter(Boolean).join(', ') || '—'},
    {key: 'login_id', label: 'User ID', render: (row) => String(row.values.login_id) || '—'},
    {key: 'stylists', label: 'Stylists', align: 'right'},
    {key: 'status', label: 'Status', render: (row) => (row.values.status === 'active' ? <StatusBadge label="Active" tone="ok" /> : <StatusBadge label="Inactive" tone="muted" />)},
    {key: 'created_at', label: 'Created', render: (row) => istDate(String(row.values.created_at))},
    {key: 'actions', label: 'Actions', align: 'right', render: (row) => <BranchRowActions branch={row as Branch} canWrite={canWrite} />},
  ];
  const empty = data.allTotal === 0
    ? <EmptyState title="No branches yet" body="Add a branch so customers know where to find you." />
    : <EmptyState title="No branches match" body="Try another search, or reset the filters." action={<Link href="/partner/branches" className="ui-btn ui-btn-outline">Reset filters</Link>} />;
  return (
    <>
      {owner && data.allTotal > 0 && <FilterBar key={listHref(filters, 1)} filters={filters} cities={data.cities} />}
      <DataTable columns={columns} rows={data.rows} empty={empty} caption="Branches" />
      <Pager filters={filters} total={data.total} />
    </>
  );
}
