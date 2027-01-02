import {z} from 'zod';

/** The shapes and rules of the owner's shop profile, for the browser and the server alike. */

const values = z.object({
  name: z.string(),
  address: z.string(),
  phone: z.string(),
  city: z.string(),
  area: z.string(),
  state: z.string(),
  postal_code: z.string(),
  description: z.string(),
  /** 0 means not stated. */
  chairs: z.number().int().nonnegative(),
  category_id: z.string(),
  category: z.string(),
  logo_upload_id: z.string(),
  banner_upload_id: z.string(),
  listing_id: z.string(),
});
const rowId = z.string().min(1);
export const salonResponse = z.object({rows: z.array(z.object({id: rowId, values}))});
export const categoriesResponse = z.object({rows: z.array(z.object({id: rowId, values: z.object({name: z.string()})}))});
export const refusalResponse = z.object({error: z.object({code: z.string()})});

export type ShopProfile = z.infer<typeof values> & {id: string};
export type Category = {id: string; name: string};
export type ImageKind = 'logo' | 'banner';
/** `unknown`: the marketplace could not be asked, so the page does not guess. */
export type Listing = 'listed' | 'not_listed' | 'unknown';

// Characters are counted as the backend counts them; `length` would count an emoji twice.
const text = (max: number) => z.string().trim().refine((value) => [...value].length <= max, `Use at most ${max} characters.`);
const PIN = 'Enter a PIN code of six digits that does not start with 0.';
const CHAIRS = 'Enter a whole number from 0 to 200, or leave it empty.';
const uploadId = z.union([z.guid(), z.literal('')]);
// Spaces and hyphens are ignored, but kept in what is saved. The API applies the same rule.
const isPhone = (value: string) => /^(\+91|0)?[1-9]\d{9}$/.test(value.replace(/[ -]/g, ''));
const phone = text(30).superRefine((value, context) => {
  if (!isPhone(value)) context.addIssue({code: 'custom', message: value === '' ? 'Enter the phone number.' : 'Enter a 10-digit phone number.'});
});

const fields = {
  name: text(120).refine((value) => value !== '', 'Enter the shop name.'),
  category_id: z.guid('Choose a category from the list.'),
  address: text(500),
  area: text(500),
  city: text(500),
  state: text(500),
  postal_code: z.string().transform((value) => value.replace(/\s/g, '')).refine((value) => /^([1-9]\d{5})?$/.test(value), PIN),
  phone,
  // Typed text, or the number it became. An empty box is 0, "not stated".
  chairs: z.union([z.string(), z.number()]).transform((value) => String(value).trim())
    .refine((value) => /^\d{0,3}$/.test(value) && Number(value) <= 200, CHAIRS)
    .transform(Number),
  description: text(500),
  logo_upload_id: uploadId,
  banner_upload_id: uploadId,
};
/** Any of the fields a PATCH may carry, and no other. */
const changesSchema = z.strictObject(fields).partial();

export type Changes = z.infer<typeof changesSchema>;
export type FieldName = keyof typeof fields;
export type FieldErrors = Partial<Record<FieldName, string>>;
/** `signIn`: the owner must sign in again before anything can be saved. */
export type SaveResult = {ok: boolean; message: string; errors?: FieldErrors; signIn?: boolean};

export const CHECK_FIELDS = 'Check the marked fields.';

export function checkChanges(input: unknown): {ok: true; changes: Changes} | {ok: false; errors: FieldErrors} {
  const parsed = changesSchema.safeParse(input);
  if (parsed.success) return {ok: true, changes: parsed.data};
  const errors: FieldErrors = {};
  for (const issue of parsed.error.issues) {
    const name = issue.path[0];
    if (typeof name === 'string' && Object.hasOwn(fields, name)) errors[name as FieldName] ??= issue.message;
  }
  return {ok: false, errors};
}

/**
 * What differs from the saved profile. Only that is sent: an image another account of the salon uploaded would
 * be refused if it were sent back, and an unchanged field must not undo someone else's edit.
 */
export function onlyChanged(changes: Changes, saved: ShopProfile): Changes {
  return Object.fromEntries(Object.entries(changes).filter(([name, value]) => value !== saved[name as FieldName]));
}

export const shownValue = (profile: ShopProfile, name: FieldName) => (name === 'chairs' && !profile.chairs ? '' : String(profile[name]));

export function means(typed: string, profile: ShopProfile, name: FieldName) {
  const checked = checkChanges({[name]: typed});
  return (checked.ok ? checked.changes[name] : typed) === profile[name];
}

export function unsaved(typed: Partial<Record<FieldName, string>>, saved: ShopProfile): FieldName[] {
  return (Object.keys(typed) as FieldName[]).filter((name) => !means(typed[name]!, saved, name));
}
