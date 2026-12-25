'use client';
import {type ChangeEvent, useState} from 'react';
import {completeUpload, presignUpload} from './actions';
import type {UploadSummary} from './model';
import {performUpload} from './upload-client';

// Styling is by class name only: production CSP is `style-src 'self'`, so no inline styles.
export function UploadField({onUploaded}: {onUploaded?: (file: UploadSummary) => void}) {
  const [status, setStatus] = useState('');
  const [busy, setBusy] = useState(false);

  async function onChange(event: ChangeEvent<HTMLInputElement>) {
    const file = event.target.files?.[0];
    if (!file) return;
    setBusy(true);
    setStatus('Uploading…');
    const result = await performUpload(file, {presign: presignUpload, complete: completeUpload});
    setBusy(false);
    event.target.value = '';
    if (result.ok) {
      setStatus('Uploaded.');
      onUploaded?.(result.data);
    } else {
      setStatus(result.error);
    }
  }

  return (
    <label className="upload-field">
      <span className="upload-field__label">Upload an image or PDF</span>
      <input
        type="file"
        accept=".jpg,.jpeg,.png,.pdf,image/jpeg,image/png,application/pdf"
        disabled={busy}
        onChange={onChange}
      />
      {status && (
        <p className="upload-field__status" role="status">
          {status}
        </p>
      )}
    </label>
  );
}
