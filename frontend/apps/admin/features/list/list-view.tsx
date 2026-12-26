'use client';

import {usePathname, useRouter} from 'next/navigation';
import {useEffect, useOptimistic, useRef, useState, useTransition, type ReactNode} from 'react';
import {FilterSelect} from './filter-select';
import {Chevron, Cross, Search, SortArrow} from './icons';
import styles from './list.module.css';
import {PAGE_SIZES, listSearch, noFilters, type Item, type ListConfig, type ListQuery, type ListResult} from './query';

export type Column = {label: string; sort?: string; className?: string | undefined};
type Props = {
  config: ListConfig;
  query: ListQuery;
  result: ListResult;
  columns: readonly Column[];
  /** One `<tr>`. */
  row: (item: Item) => ReactNode;
  /** Said when there is nothing at all to list. */
  empty: {title: string; body: string};
};

/** Search, filters, sorting and numbered pages over one server-side list. */
export function ListView({config, query, result, columns, row, empty}: Props) {
  const router = useRouter();
  const pathname = usePathname();
  // The transition keeps the old rows on screen until the new ones are ready.
  const [pending, startTransition] = useTransition();
  // Checkboxes and tags react at once, before the server answers.
  const [current, setCurrent] = useOptimistic(query);
  const [text, setText] = useState(query.search);
  const [filtersOpen, setFiltersOpen] = useState(false);
  const sentText = useRef(query.search);

  function update(patch: Partial<ListQuery>, history: 'replace' | 'push' = 'replace') {
    const next = { ...current, search: text.trim(), page: 1, ...patch };
    sentText.current = next.search;
    startTransition(() => {
      setCurrent(next);
      router[history](pathname + listSearch(config, next), { scroll: false });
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

  const setFilter = (key: string, values: string[]) => update({filters: {...current.filters, [key]: values}});

  function sortBy(key: string) {
    update({ sort: key, desc: current.sort === key && !current.desc });
  }

  function reset() {
    setText('');
    update({ filters: noFilters(config), search: '' });
  }

  const tags = config.filters.flatMap(({ key, label, text: name }) => (current.filters[key] ?? []).map((value) => ({ key, label, value, name: name(value) })));
  const [one, many] = config.noun;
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
              placeholder={config.placeholder}
              maxLength={80}
              aria-label={config.searchLabel}
            />
            {text && (
              <button type="button" className={styles.clear} aria-label="Clear search" onClick={() => { setText(''); update({ search: '' }); }}>
                <Cross />
              </button>
            )}
          </div>
          <button type="button" className={styles.filterButton} aria-expanded={filtersOpen} aria-controls="list-filters" onClick={() => setFiltersOpen(!filtersOpen)}>
            Filters
            {tags.length > 0 && <span className={styles.badge}>{tags.length}</span>}
            <Chevron up={filtersOpen} />
          </button>
        </div>
        <div id="list-filters" className={styles.filters} hidden={!filtersOpen}>
          {config.filters.map((filter) => (
            <FilterSelect
              key={filter.key}
              text={filter.text}
              label={filter.label}
              any={filter.any}
              multi={filter.multi ?? false}
              searchable={filter.searchable ?? false}
              options={result.options[filter.key] ?? []}
              selected={current.filters[filter.key] ?? []}
              onChange={(next) => setFilter(filter.key, next)}
            />
          ))}
        </div>
      </section>

      <div className={styles.summary}>
        <p className={styles.count} role="status">
          {pending ? 'Updating…' : total === all ? `${all} ${all === 1 ? one : many}` : `${total} of ${all} ${many}`}
        </p>
        {tags.map(({ key, label, value, name }) => (
          <button key={key + value} type="button" className={styles.tag} aria-label={`Remove filter: ${label} ${name}`} onClick={() => setFilter(key, (current.filters[key] ?? []).filter((item) => item !== value))}>
            {name}
            <Cross />
          </button>
        ))}
        {tags.length > 0 && <button type="button" className={styles.link} onClick={() => update({ filters: noFilters(config) })}>Clear all</button>}
        <label className={styles.sort}>
          Sort by
          <select value={current.sort} onChange={(event) => update({ sort: event.target.value, desc: false })}>
            {Object.entries(config.sorts).map(([key, label]) => <option key={key} value={key}>{label}</option>)}
          </select>
        </label>
      </div>

      {total === 0 ? (
        <div className={styles.empty}>
          <h2>{all === 0 ? empty.title : query.search ? `No ${many} found for “${query.search}”` : `No ${many} match these filters`}</h2>
          <p>{all === 0 ? empty.body : `Check the spelling, or remove a filter to see more ${many}.`}</p>
          {all > 0 && <button type="button" className={styles.primary} onClick={reset}>Show all {many}</button>}
        </div>
      ) : (
        <>
          <div className={styles.tableCard} aria-busy={pending} data-pending={pending}>
            <table className={styles.table}>
              <thead>
                <tr>
                  {columns.map(({label, sort, className}) => {
                    if (!sort) return <th key={label} scope="col" className={className ?? styles.right}>{label}</th>;
                    // "Recent" starts with the newest, so its arrow points the other way round.
                    const state = current.sort !== sort ? 'none' : current.desc !== (sort === 'recent') ? 'descending' : 'ascending';
                    return (
                      <th key={label} scope="col" aria-sort={state} className={className}>
                        <button type="button" onClick={() => sortBy(sort)}>
                          {label}
                          <SortArrow state={state} />
                        </button>
                      </th>
                    );
                  })}
                </tr>
              </thead>
              <tbody>{rows.map(row)}</tbody>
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
              <button type="button" className={styles.outline} disabled={pending || page === 1} onClick={() => update({ page: page - 1 }, 'push')}>Previous</button>
              {pageList(page, pages).map((item, i) =>
                item === 0 ? (
                  <span key={`gap${i}`} className={styles.gap}>…</span>
                ) : (
                  <button key={item} type="button" className={styles.pageNumber} aria-label={`Page ${item}`} aria-current={item === page ? 'page' : undefined} disabled={pending} onClick={() => update({ page: item }, 'push')}>
                    {item}
                  </button>
                ),
              )}
              <button type="button" className={styles.outline} disabled={pending || page === pages} onClick={() => update({ page: page + 1 }, 'push')}>Next</button>
            </div>
          </nav>
        </>
      )}
    </>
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
