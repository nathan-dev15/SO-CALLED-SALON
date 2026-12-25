// Browser-side helpers. The file is POSTed straight to S3 with the presigned POST, so these
// run in the client, not through the BFF. Validation mirrors the backend so the user hears
// "too large" or "wrong type" before anything is uploaded; the backend remains the real gate.
import type {PresignResponse, Result, UploadSummary} from './model';

export const MAX_UPLOAD_BYTES = 5 * 1024 * 1024;

const CONTENT_TYPE_BY_EXTENSION: Record<string, string> = {
  jpg: 'image/jpeg',
  jpeg: 'image/jpeg',
  png: 'image/png',
  pdf: 'application/pdf',
};
const ALLOWED_CONTENT_TYPES = new Set(['image/jpeg', 'image/png', 'application/pdf']);

function extensionOf(name: string): string {
  const dot = name.lastIndexOf('.');
  return dot >= 0 ? name.slice(dot + 1).toLowerCase() : '';
}

export type CheckedFile = {content_type: string};

/** A fast local check. Returns the canonical content type, or a message to show the user. */
export function checkFile(file: File): Result<CheckedFile> {
  const byExtension = CONTENT_TYPE_BY_EXTENSION[extensionOf(file.name)];
  if (!byExtension) return {ok: false, error: 'Choose a JPEG, PNG or PDF file.'};
  // A browser may send an empty or generic type; when it does send one it must agree.
  if (file.type && ALLOWED_CONTENT_TYPES.has(file.type) && file.type !== byExtension) {
    return {ok: false, error: 'The file type does not match its name.'};
  }
  if (file.size <= 0) return {ok: false, error: 'The file is empty.'};
  if (file.size > MAX_UPLOAD_BYTES) return {ok: false, error: 'The file is larger than 5 MB.'};
  return {ok: true, data: {content_type: byExtension}};
}

export type UploadDeps = {
  presign: (input: {filename: string; content_type: string; size: number}) => Promise<Result<PresignResponse>>;
  complete: (uploadId: string) => Promise<Result<UploadSummary>>;
  fetchImpl?: typeof fetch;
};

/** validate -> presign -> POST the file to S3 -> complete. Returns the ready file or a message. */
export async function performUpload(file: File, deps: UploadDeps): Promise<Result<UploadSummary>> {
  const checked = checkFile(file);
  if (!checked.ok) return checked;

  const presigned = await deps.presign({
    filename: file.name,
    content_type: checked.data.content_type,
    size: file.size,
  });
  if (!presigned.ok) return presigned;

  const form = new FormData();
  for (const [key, value] of Object.entries(presigned.data.fields)) form.append(key, value);
  form.append('file', file);

  const put = await (deps.fetchImpl ?? fetch)(presigned.data.url, {method: 'POST', body: form});
  if (!put.ok) return {ok: false, error: 'The file could not be uploaded. Please try again.'};

  return deps.complete(presigned.data.upload_id);
}
