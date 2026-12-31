/** A management list as it appears in the address bar. Used by the server and the browser. */

export const PAGE_SIZES = [10, 20, 50];

export type FilterDef = {
  key: string;
  label: string;
  /** What "no choice" is called. */
  any: string;
  multi?: boolean;
  searchable?: boolean;
  /** The values the API accepts; anything else in the address is dropped. */
  allowed?: readonly string[];
  /** What a value is called on screen. */
  text: (value: string) => string;
};

export type ListConfig = {
  base: string;
  /** One and many: "1 salon", "2 salons". */
  noun: readonly [string, string];
  searchLabel: string;
  placeholder: string;
  filters: readonly FilterDef[];
  sorts: Record<string, string>;
  defaultSort: string;
};

export type ListQuery = {search: string; sort: string; desc: boolean; page: number; per: number; filters: Record<string, string[]>};
export type Option = {value: string; count: number};
export type Item = {id: string; values: Record<string, string | number | boolean | null>};
export type ListResult = {
  rows: Item[];
  total: number; // after search and filters
  all: number; // before them
  page: number;
  options: Record<string, Option[]>;
};
export type RawSearchParams = Record<string, string | string[] | undefined>;

export const noFilters = (config: ListConfig): Record<string, string[]> => Object.fromEntries(config.filters.map(({key}) => [key, []]));

export function parseList(config: ListConfig, raw: RawSearchParams): ListQuery {
  const list = (key: string) => {
    const value = raw[key];
    return value === undefined ? [] : Array.isArray(value) ? value : [value];
  };
  const one = (key: string) => list(key)[0] ?? '';
  const per = Number(one('per'));
  const page = Math.floor(Number(one('page')));
  const sort = one('sort');
  return {
    search: one('search').slice(0, 80),
    sort: Object.hasOwn(config.sorts, sort) ? sort : config.defaultSort,
    desc: one('dir') === 'desc',
    page: page > 0 ? Math.min(page, 1_000_000) : 1,
    per: PAGE_SIZES.includes(per) ? per : PAGE_SIZES[0]!,
    filters: Object.fromEntries(config.filters.map(({key, multi, allowed}) => {
      const values = list(key).filter((value) => value.length <= 120 && (allowed?.includes(value) ?? true)).slice(0, 100);
      return [key, multi ? values : values.slice(0, 1)];
    })),
  };
}

/** query -> address. Defaults are left out so the address stays short. */
export function listSearch(config: ListConfig, query: ListQuery): string {
  const params = new URLSearchParams();
  if (query.search) params.set('search', query.search);
  for (const {key} of config.filters) for (const value of query.filters[key] ?? []) params.append(key, value);
  if (query.sort !== config.defaultSort) params.set('sort', query.sort);
  if (query.desc) params.set('dir', 'desc');
  if (query.page > 1) params.set('page', String(query.page));
  if (query.per !== PAGE_SIZES[0]) params.set('per', String(query.per));
  const text = params.toString();
  return text ? `?${text}` : '';
}

/** 1 … 4 5 6 … 20 (0 marks a gap) */
export function pageList(page: number, pages: number): number[] {
  if (pages <= 7) return Array.from({ length: pages }, (_, i) => i + 1);
  const start = Math.max(2, Math.min(page - 1, pages - 4));
  const end = Math.min(pages - 1, Math.max(page + 1, 5));
  const middle = Array.from({ length: end - start + 1 }, (_, i) => start + i);
  return [1, ...(start > 2 ? [0] : []), ...middle, ...(end < pages - 1 ? [0] : []), pages];
}
