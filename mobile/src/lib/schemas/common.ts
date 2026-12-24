/**
 * Shared API primitives: the one error envelope, the session shapes, and paging.
 *
 * Read from `backend/app/` during the Phase 0 audit — see `docs/MOBILE_API_MAPPING.md`.
 * Nothing here is invented. Feature schemas belong to Kavya and Manoj, not to this file.
 */

import { z } from 'zod';

/**
 * The one error shape the API returns, from `app/core/errors.py`:
 * `{"error": {"code", "message", "request_id"}}`.
 */
export const errorEnvelopeSchema = z.object({
  error: z.object({
    code: z.string(),
    message: z.string(),
    request_id: z.string().nullish(),
  }),
});

export type ErrorEnvelope = z.infer<typeof errorEnvelopeSchema>;

/** `POST /api/v1/auth/login` -> `Token`. `expires_in` is seconds; the session is absolute. */
export const tokenSchema = z.object({
  access_token: z.string().min(1).max(512),
  expires_in: z.number().int().positive(),
});

export type Token = z.infer<typeof tokenSchema>;

/** The backend's roles, exactly as `app/core/permissions.py` spells them. */
export const roleSchema = z.enum([
  'CUSTOMER',
  'TENANT_ADMIN',
  'STYLIST',
  'SUPER_ADMIN',
]);

export type Role = z.infer<typeof roleSchema>;

/**
 * `GET /api/v1/session` -> `SessionInfo`. The route is `response_model_exclude_none`, so
 * optional fields are *absent*, never `null`.
 */
export const sessionInfoSchema = z.object({
  role: roleSchema,
  permissions: z.array(z.string()),
  display_name: z.string().optional(),
  mfa_verified: z.boolean().optional(),
  salon_status: z.enum(['active', 'suspended']).optional(),
});

export type SessionInfo = z.infer<typeof sessionInfoSchema>;

/** `{accepted: true}`, returned by several auth routes. */
export const acceptedSchema = z.object({ accepted: z.boolean() });

/**
 * Money. The API sends `Decimal`, which serialises as a JSON number or string depending on
 * the route; we keep the text and never do arithmetic on the device. Prices, totals and
 * availability are the backend's answer, not ours.
 */
export const decimalStringSchema = z.union([z.string(), z.number()]).transform(String);

/**
 * Paging, matching `app/core/paging.py`: `limit` defaults to 50 and is 1..100, and `cursor`
 * is opaque base64. Confirmed by Arjun as the convention `GET /public/salons` will follow,
 * so the app never invents a second paging style.
 */
export const PAGE_LIMIT_DEFAULT = 50;
export const PAGE_LIMIT_MAX = 100;

export function pagedSchema<T extends z.ZodTypeAny>(item: T) {
  return z.object({
    items: z.array(item),
    next_cursor: z.string().nullish(),
  });
}

/** The booking hold, fixed at 120 s for v1 (`HOLD_SECONDS`, shared with the web app). */
export const HOLD_SECONDS = 120;
