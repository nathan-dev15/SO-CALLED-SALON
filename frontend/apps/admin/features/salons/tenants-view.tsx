'use client';

import Link from 'next/link';
import {usePathname, useRouter} from 'next/navigation';
import {useEffect, useOptimistic, useRef, useState, useTransition} from 'react';
import {Popover} from '../../components/popover';
import {ManageDrawer, VerificationDrawer} from './drawers';
import {FilterSelect} from './filter-select';
import {Chevron, Cross, Dots, Search, SortArrow} from './icons';
import {FILTERS, NO_FILTERS, PAGE_SIZES, SORTS, STATUS_LABELS, optionLabel, toSearch, type SortKey, type Tenant, type TenantQuery, type TenantResult} from './query';
import styles from './tenants.module.css';

const COLUMNS: {key: Exclude<SortKey, 'recent'>; label: string; width: string | undefined}[] = [
  {key: 'name', label: 'Shop', width: styles.colName},
  {key: 'email', label: 'Owner email', width: styles.colEmail},
  {key: 'plan', label: 'Plan', width: styles.colPlan},
  {key: 'status', label: 'Status', width: styles.colStatus},
  {key: 'id', label: 'Tenant ID', width: styles.colId},
];

export function TenantsView({ query, result, canWrite }: { query: TenantQuery; result: TenantResult; canWrite: boolean }) {
  const router = useRouter();
  const pathname = usePathname();
  // The transition keeps the old rows on screen until the new ones are ready.
  const [pending, startTransition] = useTransition();
  // Checkboxes and tags react at once, before the server answers.
  const [current, setCurrent] = useOptimistic(query);
  const [text, setText] = useState(query.search);
  const [filtersOpen, setFiltersOpen] = useState(false);
  const sentText = useRef(query.search);

  function update(patch: Partial<TenantQuery>, history: 'replace' | 'push' = 'replace') {
    const next = { ...current, search: text.trim(), page: 1, ...patch };
    sentText.current = next.search;
    startTransition(() => {
      setCurrent(next);
      router[history](pathname + toSearch(next), { scroll: false });
    });
  }

  // Search 300ms after typing stops.
  useEffect(() => {
    if (text.trim() === current.search) return;
    const timer = setTimeout(() => update({}), 300);
    return () => clearTimeout(timer);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [text, current]);

  // Keep the box right when the browser's Back button changes the search.
  useEffect(() => {
    if (query.search === sentText.current) return;
    sentText.current = query.search;
    setText(query.search);
  }, [query.search]);

  function sortBy(key: SortKey) {
    update({ sort: key, desc: current.sort === key && !current.desc });
  }

  function reset() {
    setText('');
    update({ ...NO_FILTERS, search: '' });
  }

  const tags = FILTERS.flatMap(({ key, label }) => current[key].map((value) => ({ key, label, value })));
  const { rows, total, all, page } = result;
  const pages = Math.max(1, Math.ceil(total / query.per));
  const first = (page - 1) * query.per;

  return (
    <>
      <section className={styles.card} aria-label="Search and filters">
        <div className={styles.toolbar}>
          <div className={styles.search}>
            <Search />
            <input
              value={text}
              onChange={(event) => setText(event.target.value)}
              placeholder="Search shop, owner email or tenant ID"
              maxLength={80}
              aria-label="Search tenants"
            />
            {text && (
              <button type="button" className={styles.clear} aria-label="Clear search" onClick={() => { setText(''); update({ search: '' }); }}>
                <Cross />
              </button>
            )}
          </div>
          <button type="button" className={styles.filterButton} aria-expanded={filtersOpen} aria-controls="tenant-filters" onClick={() => setFiltersOpen(!filtersOpen)}>
            Filters
            {tags.length > 0 && <span className={styles.badge}>{tags.length}</span>}
            <Chevron up={filtersOpen} />
          </button>
        </div>
        <div id="tenant-filters" className={styles.filters} hidden={!filtersOpen}>
          {FILTERS.map((filter) => (
            <FilterSelect
              key={filter.key}
              filter={filter.key}
              label={filter.label}
              any={filter.any}
              multi={filter.multi}
              searchable={filter.searchable}
              options={result.options[filter.key] ?? []}
              selected={current[filter.key]}
              onChange={(next) => update({ [filter.key]: next })}
            />
          ))}
        </div>
      </section>

      <div className={styles.summary}>
        <p className={styles.count} role="status">
          {pending ? 'Updating…' : total === all ? `${all} tenants` : `${total} of ${all} tenants`}
        </p>
        {tags.map(({ key, label, value }) => (
          <button key={key + value} type="button" className={styles.tag} aria-label={`Remove filter: ${label} ${optionLabel(key, value)}`} onClick={() => update({ [key]: current[key].filter((item) => item !== value) })}>
            {optionLabel(key, value)}
            <Cross />
          </button>
        ))}
        {tags.length > 0 && <button type="button" className={styles.link} onClick={() => update(NO_FILTERS)}>Clear all</button>}
        <label className={styles.sort}>
          Sort by
          <select value={current.sort} onChange={(event) => update({ sort: event.target.value as SortKey, desc: false })}>
            {Object.entries(SORTS).map(([key, label]) => <option key={key} value={key}>{label}</option>)}
          </select>
        </label>
      </div>

      {total === 0 ? (
        <div className={styles.empty}>
          <h2>{all === 0 ? 'No salons yet.' : query.search ? `No tenants found for “${query.search}”` : 'No tenants match these filters'}</h2>
          <p>{all === 0 ? 'Create the first one to invite its owner.' : 'Check the spelling, or remove a filter to see more tenants.'}</p>
          {all > 0 && <button type="button" className={styles.primary} onClick={reset}>Show all tenants</button>}
        </div>
      ) : (
        <>
          <div className={styles.tableCard} aria-busy={pending} data-pending={pending}>
            <table className={styles.table}>
              <thead>
                <tr>
                  {COLUMNS.map(({ key, label, width }) => {
                    const state = current.sort !== key ? 'none' : current.desc ? 'descending' : 'ascending';
                    return (
                      <th key={key} scope="col" aria-sort={state} className={width}>
                        <button type="button" onClick={() => sortBy(key)}>
                          {label}
                          <SortArrow state={state} />
                        </button>
                      </th>
                    );
                  })}
                  <th scope="col" className={styles.right}>Actions</th>
                </tr>
              </thead>
              <tbody>{rows.map((tenant) => <Row key={tenant.id} tenant={tenant} canWrite={canWrite} />)}</tbody>
            </table>
          </div>

          <nav className={styles.pager} aria-label="Pages">
            <p>Showing {first + 1}–{first + rows.length} of {total}</p>
            <label className={styles.perPage}>
              Rows per page
              <select value={current.per} onChange={(event) => update({ per: Number(event.target.value) })}>
                {PAGE_SIZES.map((size) => <option key={size}>{size}</option>)}
              </select>
            </label>
            <div className={styles.pages}>
              <button type="button" className={styles.outline} disabled={page === 1} onClick={() => update({ page: page - 1 }, 'push')}>Previous</button>
              {pageList(page, pages).map((item, i) =>
                item === 0 ? (
                  <span key={`gap${i}`} className={styles.gap}>…</span>
                ) : (
                  <button key={item} type="button" className={styles.pageNumber} aria-label={`Page ${item}`} aria-current={item === page ? 'page' : undefined} onClick={() => update({ page: item }, 'push')}>
                    {item}
                  </button>
                ),
              )}
              <button type="button" className={styles.outline} disabled={page === pages} onClick={() => update({ page: page + 1 }, 'push')}>Next</button>
            </div>
          </nav>
        </>
      )}
    </>
  );
}

function Row({ tenant, canWrite }: { tenant: Tenant; canWrite: boolean }) {
  // Kept here, not in the menu: the menu's contents are removed when it closes.
  const [drawer, setDrawer] = useState<'manage' | 'verification' | null>(null);
  const value = (key: string) => String(tenant.values[key] ?? '');
  const name = value('name');
  const place = [value('area'), value('city')].filter(Boolean).join(', ') || 'No address yet';
  const status = value('status');
  const label = STATUS_LABELS[status] ?? status;
  const id = encodeURIComponent(tenant.id);
  return (
    <tr>
      <th scope="row">
        <strong>{name}</strong>
        <small>{place} · {value('postal_code') ? `PIN ${value('postal_code')}` : 'PIN pending'}</small>
      </th>
      <td>
        {value('owner_email') || '—'}
        {value('owner_status') === 'invited' && <small>Invited, not yet accepted</small>}
      </td>
      <td>{value('plan') || 'No plan'}</td>
      <td><span className={styles.status} data-status={label}>{label}</span></td>
      {/* The first part of the salon's real id, short enough to read out. */}
      <td><code>{tenant.id.slice(0, 8).toUpperCase()}</code></td>
      <td>
        <div className={styles.actions}>
          {canWrite && <button type="button" className={styles.outline} aria-label={`Manage ${name}`} onClick={() => setDrawer('manage')}>Manage</button>}
          <Popover className={styles.more!} label={`More actions for ${name}`} width={180} height={160} align="right" trigger={<Dots />}>
            {(close) => (
              <div className={styles.options}>
                <Link href={`/dashboard/appointments?salon=${id}`} prefetch={false} className={styles.option}>Bookings</Link>
                {canWrite && <button type="button" className={styles.option} onClick={() => { close(); setDrawer('verification'); }}>Verification</button>}
                <Link href={`/dashboard/audit?salon=${id}`} prefetch={false} className={styles.option}>Activity</Link>
              </div>
            )}
          </Popover>
        </div>
        {canWrite && (
          <>
            <ManageDrawer row={tenant} open={drawer === 'manage'} onClose={() => setDrawer(null)} />
            <VerificationDrawer row={tenant} open={drawer === 'verification'} onClose={() => setDrawer(null)} />
          </>
        )}
      </td>
    </tr>
  );
}

/** 1 … 4 5 6 … 20 (0 marks a gap) */
function pageList(page: number, pages: number): number[] {
  if (pages <= 7) return Array.from({ length: pages }, (_, i) => i + 1);
  const start = Math.max(2, Math.min(page - 1, pages - 4));
  const end = Math.min(pages - 1, Math.max(page + 1, 5));
  const middle = Array.from({ length: end - start + 1 }, (_, i) => start + i);
  return [1, ...(start > 2 ? [0] : []), ...middle, ...(end < pages - 1 ? [0] : []), pages];
}
