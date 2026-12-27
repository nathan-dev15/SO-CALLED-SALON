'use server';
import {revalidatePath} from 'next/cache';
import {notFound} from 'next/navigation';
import {z} from 'zod';
import {backend} from '../../lib/backend';
import {moduleFor} from '../management/config';
import {authorize} from '../management/repository';
import {PHONE_PREFIX} from './phone';
// Salon onboarding and approval (BACKEND_API_DESIGN.md 8). The generic editor cannot do this: create and edit
// take different fields, and resending an invitation is a separate call.

export type SalonResult = {ok: boolean; message: string; access?: {loginUrl: string; email: string; password: string | null}};
export type CodeResult = {ok: boolean; message: string; id?: string};

const text = z.string().trim().min(1).max(200);
// The backend allows 1 to 120 characters for the salon and owner names.
const personOrSalonName = text.max(120);
// Optional on the backend: left out keeps what is stored, an empty string means "not known yet".
const optional = z.string().trim().max(500).optional();
const placeInput = {
  address: optional,
  // The field starts with the country code; with no number after it, there is no phone.
  phone: z.string().trim().max(30).transform((value) => (value === PHONE_PREFIX.trim() ? '' : value)).optional(),
  state: optional,
  postal_code: z.string().trim().regex(/^([1-9]\d{5})?$/).optional(),
};
const createInput = z.object({name: personOrSalonName, owner_name: personOrSalonName, owner_email: z.email().max(254), city: text, area: text, ...placeInput,
  plan_id: z.union([z.uuid(), z.literal('')]).optional(), status: z.enum(['pending', 'approved']).optional(), category_id: z.uuid(), email_code_id: z.uuid()});
const category = z.union([z.uuid(), z.literal('')]).optional();
const editInput = createInput.pick({name: true, city: true, area: true, address: true, phone: true, state: true, postal_code: true}).extend({category_id: category});
const accessReply = z.object({id: z.string(), login_url: z.url(), temporary_password: z.string().nullable()});
const ownerEmailInput = z.object({owner_email: z.string().trim().toLowerCase().pipe(createInput.shape.owner_email)});
const salonId = z.string().regex(/^[A-Za-z0-9_-]{1,64}$/);

const failed = (message: string): SalonResult => ({ok: false, message});

// Every argument of an action comes from the browser, so each one checks the session and permission itself.
async function writerToken() {
  const {mod, token, session} = await authorize('SUPER_ADMIN', 'tenants');
  if (!session.permissions.includes(mod.writePermission)) notFound();
  return token;
}

type Write = {method: 'POST' | 'PATCH'; body?: object; suffix?: string; saved: string; conflict: string; refused?: string};

async function write(token: string, {method, body, suffix, saved, conflict, refused = 'The backend refused these values. Check each field.'}: Write): Promise<SalonResult> {
  let status: number;
  try {
    const response = await backend(
      moduleFor('SUPER_ADMIN', 'tenants')!.endpoint,
      {method, headers: {Authorization: `Bearer ${token}`, 'Content-Type': 'application/json'}, body: body && JSON.stringify(body)},
      {},
      suffix,
    );
    if (response.ok) {
      revalidatePath('/dashboard', 'layout');
      return {ok: true, message: saved};
    }
    status = response.status;
  } catch {
    return failed('Service unavailable. Try again.');
  }
  if (status === 404) return failed('This salon was not found. Reload the page.');
  if (status === 409) return failed(conflict);
  if (status === 422) return failed(refused);
  if (status === 429) return failed('Too many requests. Wait a few minutes and try again.');
  return failed('Service unavailable. Try again.');
}

const invalidInput = (error: z.ZodError) => {
  const wrong = (field: string) => error.issues.some((issue) => issue.path[0] === field);
  if (wrong('owner_email')) return failed('Enter a valid owner email.');
  return failed(wrong('postal_code') ? 'Enter a 6-digit PIN code, or leave it empty.' : 'Check all fields.');
};

type Handover = {suffix?: string; body?: object; email: string; saved: string; conflict: string; refused: string};

/** A call that answers with how the owner signs in. The password goes back to the screen and nowhere else. */
async function handOver(token: string, {suffix, body, email, saved, conflict, refused}: Handover): Promise<SalonResult> {
  let response: Response;
  try {
    response = await backend(
      moduleFor('SUPER_ADMIN', 'tenants')!.endpoint,
      {method: 'POST', headers: {Authorization: `Bearer ${token}`, 'Content-Type': 'application/json'}, body: body && JSON.stringify(body)},
      {},
      suffix,
    );
    if (response.ok) {
      revalidatePath('/dashboard', 'layout');
      const reply = accessReply.safeParse(await response.json().catch(() => null));
      if (!reply.success) return {ok: true, message: saved};
      return {ok: true, message: saved, access: {loginUrl: reply.data.login_url, email, password: reply.data.temporary_password}};
    }
  } catch {
    return failed('Service unavailable. Try again.');
  }
  if (response.status === 404) return failed('This salon was not found. Reload the page.');
  if (response.status === 409) return failed(conflict);
  if (response.status === 422) return failed(refused);
  if (response.status === 429) return failed('Too many requests. Wait a few minutes and try again.');
  return failed('Service unavailable. Try again.');
}

export async function createSalon(_previous: SalonResult, form: FormData): Promise<SalonResult> {
  const token = await writerToken();
  if (!(form instanceof FormData)) return failed('Invalid request.');
  const values = createInput.safeParse(Object.fromEntries(form));
  if (!values.success) return invalidInput(values.error);
  return handOver(token, {
    // No plan is sent by leaving it out; the backend refuses an empty one.
    body: {values: {...values.data, plan_id: values.data.plan_id || undefined}},
    email: values.data.owner_email,
    saved: 'Tenant created.',
    conflict: 'This owner email is already registered.',
    refused: 'The backend refused these values. Check each field, and verify the owner email again.',
  });
}

const emailOnly = ownerEmailInput.shape.owner_email;

export async function newTemporaryPassword(id: string, email: string, _previous: SalonResult): Promise<SalonResult> {
  const token = await writerToken();
  const to = emailOnly.safeParse(email);
  if (!salonId.safeParse(id).success || !to.success) return failed('Invalid request.');
  return handOver(token, {
    suffix: `/${id}/temporary-password`,
    email: to.data,
    saved: 'New temporary password made. The earlier one no longer works.',
    conflict: 'The owner has already set their own password.',
    refused: 'The backend refused this request.',
  });
}

const codeReply = z.object({id: z.uuid()});

export async function sendOwnerCode(email: string, name: string): Promise<CodeResult> {
  const token = await writerToken();
  const values = z.object({owner_email: emailOnly, owner_name: personOrSalonName}).safeParse({owner_email: email, owner_name: name});
  if (!values.success) return failed('Enter the owner name and a valid email.');
  try {
    const response = await backend(
      moduleFor('SUPER_ADMIN', 'tenants')!.endpoint,
      {method: 'POST', headers: {Authorization: `Bearer ${token}`, 'Content-Type': 'application/json'}, body: JSON.stringify({values: values.data})},
      {},
      '/email-code',
    );
    if (response.ok) {
      const {id} = codeReply.parse(await response.json());
      // Requested, not sent: the email worker sends it and this screen cannot know when.
      return {ok: true, id, message: `Code requested for ${values.data.owner_email}. Ask the owner to read it to you.`};
    }
    if (response.status === 409) return failed('This email address already works at a business.');
    if (response.status === 422) return failed('This email address cannot be used for a salon owner.');
    if (response.status === 429) return failed('Too many codes for this address. Try again in an hour.');
  } catch {
    // Falls through to the general answer.
  }
  return failed('Service unavailable. Try again.');
}

export async function verifyOwnerCode(id: string, code: string): Promise<CodeResult> {
  const token = await writerToken();
  if (!z.uuid().safeParse(id).success || !/^\d{6}$/.test(code)) return failed('Enter the 6-digit code.');
  return write(token, {
    method: 'POST',
    body: {values: {code}},
    suffix: `/email-code/${id}/verify`,
    saved: 'Email verified.',
    conflict: 'Send a new code.',
    refused: 'That code is wrong or has expired.',
  });
}

export async function updateSalon(id: string, _previous: SalonResult, form: FormData): Promise<SalonResult> {
  const token = await writerToken();
  if (!salonId.safeParse(id).success || !(form instanceof FormData)) return failed('Invalid request.');
  const values = editInput.safeParse(Object.fromEntries(form));
  if (!values.success) return invalidInput(values.error);
  return write(token, {
    method: 'PATCH',
    body: {id, values: {...values.data, category_id: values.data.category_id || undefined}},
    saved: 'Saved.',
    conflict: 'Another salon already has these details.',
  });
}

// Only while the owner has not accepted the invitation (D-017); the backend enforces that.
export async function changeOwnerEmail(id: string, _previous: SalonResult, form: FormData): Promise<SalonResult> {
  const token = await writerToken();
  if (!salonId.safeParse(id).success || !(form instanceof FormData)) return failed('Invalid request.');
  const values = ownerEmailInput.safeParse(Object.fromEntries(form));
  if (!values.success) return invalidInput(values.error);
  return write(token, {
    method: 'PATCH',
    body: {id, values: values.data},
    saved: 'Owner email saved.',
    conflict: 'The owner has already accepted, or this email address already owns or works at a business.',
    refused: 'This email address cannot be used for a salon owner.',
  });
}

export async function setApproval(id: string, approve: boolean, _previous: SalonResult): Promise<SalonResult> {
  const token = await writerToken();
  if (!salonId.safeParse(id).success || typeof approve !== 'boolean') return failed('Invalid request.');
  return write(token, {
    method: 'PATCH',
    body: {id, values: {status: approve ? 'approved' : 'pending'}},
    saved: approve ? 'Salon approved.' : 'Approval withdrawn.',
    conflict: 'The salon changed in the meantime. Reload the page.',
  });
}

const statusInput = z.enum(['active', 'rejected', 'suspended']);
export type SalonStatus = z.infer<typeof statusInput>;
const statusMessages: Record<SalonStatus, string> = {active: 'Salon is active.', rejected: 'Salon rejected.', suspended: 'Salon suspended.'};

// PATCH /api/v1/admin/tenants/{id}/status. The backend allows pending to active or rejected, active to
// suspended and suspended to active; anything else is a 422, shown as a state change that is not allowed.
export async function changeStatus(id: string, status: SalonStatus, _previous: SalonResult): Promise<SalonResult> {
  const token = await writerToken();
  const parsed = statusInput.safeParse(status);
  if (!salonId.safeParse(id).success || !parsed.success) return failed('Invalid request.');
  return write(token, {
    method: 'PATCH',
    body: {status: parsed.data},
    suffix: `/${id}/status`,
    saved: statusMessages[parsed.data],
    conflict: 'The salon changed in the meantime. Reload the page.',
    refused: 'This salon cannot move to that status from its current one. Reload the page.',
  });
}

export async function resendInvitation(id: string, _previous: SalonResult): Promise<SalonResult> {
  const token = await writerToken();
  if (!salonId.safeParse(id).success) return failed('Invalid request.');
  return write(token, {
    method: 'POST',
    suffix: `/${id}/invite`,
    saved: 'A new invitation is on its way to the owner.',
    conflict: 'The owner has already accepted the invitation.',
  });
}
