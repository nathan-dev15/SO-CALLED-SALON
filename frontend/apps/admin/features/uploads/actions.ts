'use server';
import {z} from 'zod';
import {request} from './repository';
import {presignResponse, uploadId, uploadSummary} from './model';

const presignInput = z.object({
  filename: z.string().min(1).max(255),
  content_type: z.string().min(1).max(255),
  size: z.number().int().positive(),
});

/** Step 1 of the promo-banner upload: ask the backend for a presigned POST. */
export async function presignUpload(input: unknown) {
  const p = presignInput.safeParse(input);
  if (!p.success) return {ok: false as const, error: 'Choose a valid image.'};
  return request('UPLOADS_PRESIGN_PATH', presignResponse, {body: p.data});
}

/** Step 3: the bytes have reached storage; tell the backend to finalise the upload. */
export async function completeUpload(input: unknown) {
  const p = uploadId.safeParse(input);
  if (!p.success) return {ok: false as const, error: 'Invalid request.'};
  return request('UPLOADS_PATH', uploadSummary, {method: 'POST', suffix: `/${p.data}/complete`});
}
