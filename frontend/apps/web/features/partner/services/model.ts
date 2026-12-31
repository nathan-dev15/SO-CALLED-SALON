import {z} from 'zod';
import type {ListConfig} from '@salon/ui/list/query';

/** The shapes and rules of the owner's services, for the browser and the server alike. */

export const GROUPS = {everyone: 'Everyone', men: 'Men', women: 'Women', kids: 'Kids'} as const;
export type Group = keyof typeof GROUPS;
const groups = Object.keys(GROUPS) as [Group, ...Group[]];
export const groupName = (value: string) => (Object.hasOwn(GROUPS, value) ? GROUPS[value as Group] : value);

const values = z.object({
  name: z.string(),
  price: z.number(),
  duration_minutes: z.number(),
  category: z.string(),
  customer_group: z.string(),
  active: z.boolean(),
  /** Names to read; the ids are for the form. */
  stylists: z.string(),
  stylist_ids: z.string(),
});
const count = z.number().int().nonnegative();
export const listResponse = z.object({
  rows: z.array(z.object({id: z.string().min(1), values})),
  total: count,
  all_total: count,
  options: z.record(z.string(), z.array(z.object({value: z.string(), count}))),
});
export const choicesResponse = z.object({categories: z.array(z.string()), stylists: z.array(z.object({id: z.guid(), name: z.string()}))});
export const refusalResponse = z.object({error: z.object({code: z.string()})});

/** Excel bulk upload. Kept in step with the backend's 2 MiB cap and response shapes. */
export const MAX_IMPORT_BYTES = 2 * 1024 * 1024;
const importProblem = z.object({row: z.number().int(), messages: z.array(z.string())});
const importAdding = z.object({row: z.number().int(), name: z.string(), price: z.number(), duration_minutes: z.number().int(), category: z.string(), customer_group: z.string(), stylists: z.string()});
export const importCheckResponse = z.object({total: count, valid: count, invalid: count, adding: z.array(importAdding), problems: z.array(importProblem)});
export const importResultResponse = z.object({added: count});
export type ImportCheck = z.infer<typeof importCheckResponse>;

export type Service = z.infer<typeof values> & {id: string};
export type Choices = z.infer<typeof choicesResponse>;

export const SERVICES: ListConfig = {
  base: '/partner/services',
  noun: ['service', 'services'],
  searchLabel: 'Search services',
  placeholder: 'Search service or category',
  filters: [
    {key: 'status', label: 'Status', any: 'All statuses', allowed: ['active', 'inactive'], text: (v) => (v === 'active' ? 'Active' : 'Inactive')},
    {key: 'category', label: 'Category', any: 'All categories', text: (v) => v},
    {key: 'customer_group', label: 'Customer group', any: 'All groups', allowed: groups, text: groupName},
  ],
  sorts: {name: 'Service', category: 'Category', price: 'Price', duration: 'Duration', customer_group: 'Customer group', stylists: 'Number of stylists', status: 'Status', recent: 'Recently added'},
  defaultSort: 'name',
};

const PRICE = 'Enter a price such as 200 or 199.50.';
const MINUTES = 'Enter whole minutes from 1 to 1440.';
const fields = {
  // Characters are counted as the backend counts them; `length` would count an emoji twice.
  name: z.string().trim().min(1, 'Enter the service name.').refine((v) => [...v].length <= 120, 'Use at most 120 characters.').refine((v) => !v.includes('\0'), 'Enter the service name.'),
  category: z.string().trim().min(1, 'Choose a category.').max(120, 'Choose a category.'),
  // Typed text, or the number it became in the browser.
  price: z.union([z.string(), z.number()]).transform((v) => String(v).trim()).refine((v) => /^\d{1,8}(\.\d{1,2})?$/.test(v), PRICE).transform(Number),
  duration_minutes: z.union([z.string(), z.number()]).transform((v) => String(v).trim()).refine((v) => /^\d{1,4}$/.test(v) && Number(v) >= 1 && Number(v) <= 1440, MINUTES).transform(Number),
  customer_group: z.enum(groups, 'Choose who it is for.'),
  stylist_ids: z.array(z.guid()).max(500).refine((ids) => new Set(ids).size === ids.length),
};
const whole = z.strictObject(fields);
const some = whole.partial();

export type NewService = z.infer<typeof whole>;
export type Changes = z.infer<typeof some>;
export type FieldName = keyof typeof fields;
export type FieldErrors = Partial<Record<FieldName, string>>;
export type SaveResult = {ok: boolean; message: string; errors?: FieldErrors};
type Checked<T> = {ok: true; values: T} | {ok: false; errors: FieldErrors};

export const CHECK_FIELDS = 'Check the marked fields.';

function check<T>(schema: z.ZodType<T>, input: unknown): Checked<T> {
  const parsed = schema.safeParse(input);
  if (parsed.success) return {ok: true, values: parsed.data};
  const errors: FieldErrors = {};
  for (const issue of parsed.error.issues) {
    const name = issue.path[0];
    if (typeof name === 'string' && Object.hasOwn(fields, name)) errors[name as FieldName] ??= issue.message;
  }
  return {ok: false, errors};
}
export const checkNew = (input: unknown): Checked<NewService> => check(whole, input);
export const checkChanges = (input: unknown): Checked<Changes> => check(some, input);

export const stylistIds = (service: Service) => service.stylist_ids.split(',').filter(Boolean);

/** Only what differs is sent, so an unchanged field cannot undo someone else's edit. */
export function onlyChanged(typed: NewService, saved: Service): Changes {
  const before = new Set(stylistIds(saved));
  const same = typed.stylist_ids.length === before.size && typed.stylist_ids.every((id) => before.has(id));
  const {stylist_ids: chosen, ...rest} = typed;
  const changed = Object.entries(rest).filter(([name, value]) => value !== saved[name as keyof typeof rest]);
  return {...Object.fromEntries(changed), ...(same ? {} : {stylist_ids: chosen})};
}
