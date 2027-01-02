import {z} from 'zod';

export const PAGE_SIZE = 10;
export const LOGO_MAX_BYTES = 2 * 1024 * 1024;

const text = z.string().catch('');
export const branchSchema = z.object({
  id: z.string().min(1),
  values: z.object({
    name: z.string(),
    address: text,
    city: text,
    state: text,
    postal_code: text,
    phone: text,
    status: z.enum(['active', 'inactive']),
    login_id: text,
    logo_upload_id: text,
    stylists: z.number().catch(0),
    created_at: text,
    is_main: z.boolean().catch(false),
  }),
});
export type Branch = z.infer<typeof branchSchema>;
export type BranchPage = {
  rows: Branch[];
  total: number;
  allTotal: number;
  cities: {value: string; count: number}[];
};
export type Filters = {search: string; city: string; status: string; page: number};

export const listSchema = z.object({
  rows: z.array(branchSchema).default([]),
  next_cursor: z.string().nullish(),
  total: z.number().catch(0),
  all_total: z.number().catch(0),
  options: z.object({city: z.array(z.object({value: z.string(), count: z.number()})).default([])}).catch({city: []}),
});

const one = (value: string | string[] | undefined) => (typeof value === 'string' ? value.slice(0, 80) : '');

/** What the address bar asks for. Anything unexpected is dropped rather than sent on. */
export function readFilters(query: Record<string, string | string[] | undefined>): Filters {
  const status = one(query.status);
  const page = Number(one(query.page));
  return {
    search: one(query.search).trim(),
    city: one(query.city),
    status: status === 'active' || status === 'inactive' ? status : '',
    page: Number.isInteger(page) && page > 1 && page < 100000 ? page : 1,
  };
}

/** The address of a page of the list with these filters. */
export function listHref({search, city, status}: Filters, page: number) {
  const query = new URLSearchParams(Object.entries({search, city, status, page: page > 1 ? String(page) : ''}).filter(([, value]) => value));
  return query.size ? `/partner/branches?${query}` : '/partner/branches';
}

export const initials = (name: string) => name.split(/\s+/).filter(Boolean).slice(0, 2).map((word) => word[0]!.toUpperCase()).join('');

export type FieldName = 'name' | 'login_id' | 'password' | 'confirm' | 'address' | 'city' | 'state' | 'postal_code' | 'phone' | 'status' | 'logo';
export type FieldErrors = Partial<Record<FieldName, string>>;
export type SaveResult = {ok: boolean; message: string; errors?: FieldErrors};

export const CHECK_FIELDS = 'Check the marked fields.';
const LOGIN_ID = /^[a-z0-9._-]{4,40}$/;
/** Characters as the backend counts them: an emoji is one. */
const length = (value: string) => [...value].length;

export type Entry = Record<'name' | 'login_id' | 'password' | 'confirm' | 'address' | 'city' | 'state' | 'postal_code' | 'phone' | 'status', string>;

/**
 * The problems with a form, field by field. `saved` is the branch being edited: without it the branch is new and needs
 * a User ID and a password; with it an empty password keeps the old one.
 */
export function checkBranch(entry: Entry, saved?: {login_id: string}): FieldErrors {
  const errors: FieldErrors = {};
  const need = (name: keyof Entry & FieldName, label: string, most: number) => {
    const value = entry[name].trim();
    if (!value) errors[name] = `Enter the ${label}.`;
    else if (length(value) > most) errors[name] = `The ${label} can have at most ${most} characters.`;
  };
  need('name', 'branch name', 120);
  need('address', 'address', 500);
  need('city', 'city', 500);
  need('state', 'state', 500);
  need('phone', 'phone number', 30);
  if (!/^[1-9]\d{5}$/.test(entry.postal_code.trim())) errors.postal_code = 'Enter a 6-digit PIN code.';
  if (entry.status !== 'active' && entry.status !== 'inactive') errors.status = 'Choose a status.';
  const loginId = entry.login_id.trim().toLowerCase();
  const needsLogin = !saved || saved.login_id !== '';
  if (needsLogin && !loginId) errors.login_id = 'Enter a User ID.';
  else if (loginId && !LOGIN_ID.test(loginId)) errors.login_id = 'Use 4 to 40 letters, numbers, dots, hyphens or underscores.';
  // A branch gets its password with its User ID.
  const needsPassword = !saved || (saved.login_id === '' && loginId !== '');
  if (needsPassword && !entry.password) errors.password = 'Enter a password.';
  else if (entry.password && (length(entry.password) < 8 || length(entry.password) > 128)) errors.password = 'Use 8 to 128 characters.';
  else if (entry.password && !loginId) errors.login_id = 'Enter a User ID.';
  if (entry.password !== entry.confirm) errors.confirm = 'The passwords do not match.';
  return errors;
}
