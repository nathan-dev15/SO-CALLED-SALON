'use server';
import {revalidatePath} from 'next/cache';
import {notFound} from 'next/navigation';
import {z} from 'zod';
import {backend} from '../../lib/backend';
import {moduleFor} from '../management/config';
import {authorize} from '../management/repository';
// Salon onboarding and approval (BACKEND_API_DESIGN.md 8). The generic editor cannot do this: create and edit
// take different fields, and resending an invitation is a separate call.

export type SalonResult = {ok: boolean; message: string};

const text = z.string().trim().min(1).max(200);
// The backend allows 1 to 120 characters for the salon and owner names.
const personOrSalonName = text.max(120);
// Optional on the backend: left out keeps what is stored, an empty string means "not known yet".
const optional = z.string().trim().max(500).optional();
const placeInput = {
  address: optional,
  phone: z.string().trim().max(30).optional(),
  state: optional,
  postal_code: z.string().trim().regex(/^([1-9]\d{5})?$/).optional(),
};
const createInput = z.object({name: personOrSalonName, owner_name: personOrSalonName, owner_email: z.email().max(254), city: text, area: text, ...placeInput,
  plan_id: z.union([z.uuid(), z.literal('')]).optional(), status: z.enum(['pending', 'approved']).optional()});
const editInput = createInput.pick({name: true, city: true, area: true, address: true, phone: true, state: true, postal_code: true});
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

export async function createSalon(_previous: SalonResult, form: FormData): Promise<SalonResult> {
  const token = await writerToken();
  if (!(form instanceof FormData)) return failed('Invalid request.');
  const values = createInput.safeParse(Object.fromEntries(form));
  if (!values.success) return invalidInput(values.error);
  return write(token, {
    method: 'POST',
    // No plan is sent by leaving it out; the backend refuses an empty one.
    body: {values: {...values.data, plan_id: values.data.plan_id || undefined}},
    saved: 'Salon created. The owner will receive an invitation by email.',
    conflict: 'This owner email is already registered.',
  });
}

export async function updateSalon(id: string, _previous: SalonResult, form: FormData): Promise<SalonResult> {
  const token = await writerToken();
  if (!salonId.safeParse(id).success || !(form instanceof FormData)) return failed('Invalid request.');
  const values = editInput.safeParse(Object.fromEntries(form));
  if (!values.success) return invalidInput(values.error);
  return write(token, {
    method: 'PATCH',
    body: {id, values: values.data},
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
