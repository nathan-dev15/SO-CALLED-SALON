'use client';
import {useState} from 'react';
import {formatDateTime} from '../booking/date';
import {uploadDownloadUrl} from './actions';
import type {UploadSummary} from './model';
import {UploadField} from './upload-field';

/** Sizes are capped at 5 MB, so three steps are enough. */
function sizeLabel(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${Math.round(bytes / 1024)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

/**
 * The account owner's own files: upload one, and download any of them.
 * The download link is signed by the backend for one hour and is never stored in the page.
 * Styling is by class name only: production CSP is `style-src 'self'`.
 */
export function FilesPanel({initial}: {initial: UploadSummary[]}) {
  const [files, setFiles] = useState(initial);
  const [message, setMessage] = useState('');

  async function download(id: string) {
    setMessage('');
    const result = await uploadDownloadUrl(id);
    if (!result.ok) {
      setMessage(result.error);
      return;
    }
    window.open(result.data.url, '_blank', 'noopener,noreferrer');
  }

  return (
    <section aria-labelledby="my-files-heading" className="mt-10 grid max-w-xl gap-3 rounded-xl border p-4">
      <h2 id="my-files-heading" className="text-xl font-bold">My files</h2>
      <p>
        Keep anything your salon has asked you for — a reference photo, or a form as a PDF. JPEG, PNG and PDF up to
        5 MB. Only you can open these.
      </p>
      <UploadField onUploaded={file => setFiles(current => [file, ...current])} />
      {files.length === 0 ? (
        <p>You have not uploaded anything yet.</p>
      ) : (
        <ul className="grid gap-2">
          {files.map(file => (
            <li key={file.id} className="flex items-center justify-between gap-3 rounded border p-2">
              <span>
                <span className="font-medium">{file.original_name}</span>
                <span className="block text-sm text-neutral-600">
                  {sizeLabel(file.size)} · {formatDateTime(file.created_at)}
                </span>
              </span>
              <button
                type="button"
                aria-label={`Download ${file.original_name}`}
                className="rounded border px-3 py-1 font-medium"
                onClick={() => download(file.id)}
              >
                Download
              </button>
            </li>
          ))}
        </ul>
      )}
      {message && <p role="alert">{message}</p>}
    </section>
  );
}
