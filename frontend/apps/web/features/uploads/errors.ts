// Customer-facing text for backend refusals. The backend sends {"error": {"code", "message"}};
// the code decides the text, never the backend's own wording.
const BY_CODE: Record<string, string> = {
  content_type_mismatch: 'That file did not match its type. Choose a JPEG, PNG or PDF.',
  file_too_large: 'The file is larger than 5 MB.',
  empty_file: 'The file is empty.',
  corrupt_image: 'That image could not be read. Try another file.',
  corrupt_pdf: 'That PDF could not be read. Try another file.',
  image_too_large: 'That image is too large (over 40 megapixels).',
  unsupported_file: 'Only JPEG, PNG and PDF files are allowed.',
  unsupported_content_type: 'Only JPEG, PNG and PDF files are allowed.',
};

const BY_STATUS: Record<number, string> = {
  401: 'Your session has ended. Sign in again.',
  403: 'You are not allowed to do that.',
  404: 'We could not find that file. It may have been removed.',
  422: 'That file was not accepted. Check it and try again.',
};

const GENERIC = 'Request could not be completed.';
const TOO_MANY = 'Too many requests. Wait a moment and try again.';

export function uploadMessage(status: number, code?: string): string {
  if (code && Object.hasOwn(BY_CODE, code)) return BY_CODE[code]!;
  if (status === 429) return TOO_MANY;
  return BY_STATUS[status] ?? GENERIC;
}

/** Reads the refusal of a failed response. The body is untrusted: only a short lower-case code is kept. */
export async function refusal(response: Response) {
  const body = await response.json().catch(() => null);
  const raw = body?.error?.code;
  const code = typeof raw === 'string' && /^[a-z_]{1,64}$/.test(raw) ? raw : undefined;
  return {error: uploadMessage(response.status, code), status: response.status, ...(code ? {code} : {})};
}
