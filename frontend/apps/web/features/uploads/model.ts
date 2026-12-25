import {z} from 'zod';

export const id = z.string().min(1).max(128);

/** The presigned POST the browser submits the file to (returned by the presign action). */
export const presignResponse = z.object({
  upload_id: id,
  url: z.string().url(),
  fields: z.record(z.string(), z.string()),
  key: z.string(),
});

export const uploadSummary = z.object({
  id,
  original_name: z.string(),
  content_type: z.string(),
  size: z.number().int().nonnegative(),
  created_at: z.string(),
});

export const uploadList = z.object({items: uploadSummary.array()});
export const downloadResponse = z.object({url: z.string().url()});

export type PresignResponse = z.infer<typeof presignResponse>;
export type UploadSummary = z.infer<typeof uploadSummary>;

/** `code`/`status` come from a backend refusal; absent for local checks and network failures. */
export type Result<T> = {ok: true; data: T} | {ok: false; error: string; code?: string; status?: number};
