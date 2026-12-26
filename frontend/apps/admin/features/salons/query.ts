/** The Manage tenants list as it appears in the address bar. Used by the server and the browser. */

export const SALON_BASE = '/dashboard/tenants';
export const NEW_SALON = `${SALON_BASE}/new`;

export const STATUS_LABELS: Record<string, string> = {approved: 'Active', pending: 'Pending', suspended: 'Suspended', rejected: 'Rejected', closed: 'Closed'};

export const FILTERS = [
  {key: 'status', label: 'Status', any: 'All statuses', multi: true, searchable: false},
  {key: 'city', label: 'City', any: 'All cities', multi: true, searchable: true},
  {key: 'plan', label: 'Plan', any: 'Any plan', multi: false, searchable: false},
  {key: 'invite', label: 'Owner invite', any: 'Any', multi: false, searchable: false},
  {key: 'pin', label: 'PIN code', any: 'Any', multi: false, searchable: false},
] as const;

export type FilterKey = (typeof FILTERS)[number]['key'];

/** What a filter value is called on screen. An empty plan means the salon has none. */
export function optionLabel(key: FilterKey, value: string): string {
  if (key === 'status') return STATUS_LABELS[value] ?? value;
  if (key === 'plan') return value || 'No plan';
  if (key === 'invite') return value === 'accepted' ? 'Accepted' : 'Not yet accepted';
  if (key === 'pin') return value === 'added' ? 'PIN added' : 'PIN pending';
  return value;
}

export const SORTS = {recent: 'Recently added', name: 'Shop name', email: 'Owner email', plan: 'Plan', status: 'Status', id: 'Tenant ID'} as const;
export type SortKey = keyof typeof SORTS;
export const PAGE_SIZES = [10, 20, 50];

export type TenantQuery = Record<FilterKey, string[]> & {search: string; sort: SortKey; desc: boolean; page: number; per: number};
export type Option = {value: string; count: number};
export type Tenant = {id: string; values: Record<string, string | number | boolean | null>};
export type TenantResult = {
  rows: Tenant[];
  total: number; // after search and filters
  all: number; // before them
  page: number;
  options: Partial<Record<FilterKey, Option[]>>;
};

export const NO_FILTERS = {status: [], city: [], plan: [], invite: [], pin: []} satisfies Record<FilterKey, string[]>;

export type RawSearchParams = Record<string, string | string[] | undefined>;

/** A choice the API would refuse is dropped, so a mistyped address still shows the list. */
const known: Partial<Record<FilterKey, readonly string[]>> = {status: Object.keys(STATUS_LABELS), invite: ['accepted', 'pending'], pin: ['added', 'pending']};

export function parseQuery(raw: RawSearchParams): TenantQuery {
  const list = (key: string) => {
    const value = raw[key];
    return value === undefined ? [] : Array.isArray(value) ? value : [value];
  };
  const one = (key: string) => list(key)[0] ?? '';
  const filter = (key: FilterKey) => {
    const values = list(key).filter((value) => value.length <= 120 && (known[key]?.includes(value) ?? true)).slice(0, 100);
    return FILTERS.find((item) => item.key === key)!.multi ? values : values.slice(0, 1);
  };
  const per = Number(one('per'));
  const page = Math.floor(Number(one('page')));
  const sort = one('sort');
  return {
    status: filter('status'),
    city: filter('city'),
    plan: filter('plan'),
    invite: filter('invite'),
    pin: filter('pin'),
    search: one('search').slice(0, 80),
    sort: Object.hasOwn(SORTS, sort) ? (sort as SortKey) : 'recent',
    desc: one('dir') === 'desc',
    page: page > 0 ? Math.min(page, 1_000_000) : 1,
    per: PAGE_SIZES.includes(per) ? per : PAGE_SIZES[0]!,
  };
}

/** query -> address. Defaults are left out so the address stays short. */
export function toSearch(query: TenantQuery): string {
  const params = new URLSearchParams();
  if (query.search) params.set('search', query.search);
  for (const {key} of FILTERS) for (const value of query[key]) params.append(key, value);
  if (query.sort !== 'recent') params.set('sort', query.sort);
  if (query.desc) params.set('dir', 'desc');
  if (query.page > 1) params.set('page', String(query.page));
  if (query.per !== PAGE_SIZES[0]) params.set('per', String(query.per));
  const text = params.toString();
  return text ? `?${text}` : '';
}
