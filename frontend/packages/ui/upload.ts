// The one browser-side upload: check the file, ask for a presigned POST, send the file straight to storage,
// then confirm. Both apps use it. The backend checks the same rules again and is the real gate.
export const MAX_UPLOAD_BYTES = 5 * 1024 * 1024;

export type UploadFailure = {ok: false; error: string; code?: string; status?: number};
export type UploadResult<T> = {ok: true; data: T} | UploadFailure;
export type Presigned = {upload_id: string; url: string; fields: Record<string, string>};

export type UploadDeps<S> = {
  presign: (input: {filename: string; content_type: string; size: number}) => Promise<UploadResult<Presigned>>;
  complete: (uploadId: string) => Promise<UploadResult<S>>;
  fetchImpl?: typeof fetch;
};

const IMAGES: Record<string, string> = {jpg: 'image/jpeg', jpeg: 'image/jpeg', png: 'image/png'};

const KINDS = {
  image: {types: IMAGES, noun: 'image', choose: 'Choose a JPEG or PNG image.'},
  document: {types: {...IMAGES, pdf: 'application/pdf'}, noun: 'file', choose: 'Choose a JPEG, PNG or PDF file.'},
} as const;

export function createUploader(kind: keyof typeof KINDS) {
  const {types, noun, choose} = KINDS[kind];
  const byName: Record<string, string> = types;
  const allowed = new Set(Object.values(byName));

  /** A fast local check. Returns the canonical content type, or a message to show the user. */
  function checkFile(file: File): UploadResult<{content_type: string}> {
    const dot = file.name.lastIndexOf('.');
    const type = byName[dot >= 0 ? file.name.slice(dot + 1).toLowerCase() : ''];
    if (!type) return {ok: false, error: choose};
    // A browser may send an empty or generic type; when it does send one it must agree.
    if (file.type && allowed.has(file.type) && file.type !== type) {
      return {ok: false, error: 'The file type does not match its name.'};
    }
    if (file.size <= 0) return {ok: false, error: 'The file is empty.'};
    if (file.size > MAX_UPLOAD_BYTES) return {ok: false, error: `The ${noun} is larger than 5 MB.`};
    return {ok: true, data: {content_type: type}};
  }

  /** check -> presign -> POST the file to storage -> complete. Returns the ready file or a message. */
  async function performUpload<S>(file: File, deps: UploadDeps<S>): Promise<UploadResult<S>> {
    const checked = checkFile(file);
    if (!checked.ok) return checked;

    const presigned = await deps.presign({filename: file.name, content_type: checked.data.content_type, size: file.size});
    if (!presigned.ok) return presigned;

    const form = new FormData();
    for (const [key, value] of Object.entries(presigned.data.fields)) form.append(key, value);
    form.append('file', file);

    const put = await (deps.fetchImpl ?? fetch)(presigned.data.url, {method: 'POST', body: form});
    if (!put.ok) return {ok: false, error: `The ${noun} could not be uploaded. Please try again.`};

    return deps.complete(presigned.data.upload_id);
  }

  return {checkFile, performUpload};
}
