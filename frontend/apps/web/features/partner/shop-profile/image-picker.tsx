'use client';
import {useEffect, useRef, useState, type ChangeEvent} from 'react';
import {MAX_UPLOAD_BYTES, createUploader} from '@salon/ui/upload';
import {completeUpload, presignUpload} from '../../uploads/actions';
import {savedImage} from './listing-preview';
import type {ImageKind} from './model';
import styles from './shop-profile.module.css';

const {checkFile, performUpload} = createUploader('image');

const SMALLEST: Record<ImageKind, {width: number; height: number}> = {logo: {width: 200, height: 200}, banner: {width: 1200, height: 400}};
const UNREADABLE = 'That image could not be read. Try another file.';
const FAILED = 'The image could not be uploaded. Try again.';
// The shared messages for these name PDF, which is not a choice here.
const NOT_AN_IMAGE = new Set(['content_type_mismatch', 'unsupported_file', 'unsupported_content_type']);

/** The problem with a chosen file, or `null`. Type and size first, because they need no decoding. */
async function problemWith(kind: ImageKind, file: File): Promise<string | null> {
  if (file.size > MAX_UPLOAD_BYTES) {
    const ext = file.name.slice(file.name.lastIndexOf('.') + 1).toLowerCase();
    if (ext === 'jpg' || ext === 'jpeg' || ext === 'png') {
      const mb = Math.ceil(file.size / (1024 * 1024) * 10) / 10;
      return `This image is ${mb} MB. The most you can upload is 5 MB.`;
    }
  }
  const checked = checkFile(file);
  if (!checked.ok) return checked.error;
  try {
    const image = await createImageBitmap(file);
    const {width, height} = image;
    image.close();
    const least = SMALLEST[kind];
    return width < least.width || height < least.height
      ? `The ${kind} must be at least ${least.width} x ${least.height} pixels. This one is ${width} x ${height}.`
      : null;
  } catch {
    return UNREADABLE;
  }
}

type Props = {
  kind: ImageKind;
  label: string;
  /** The saved upload id, `""` when there is none. */
  saved: string;
  /** The choice waiting to be saved: an upload id, `""` to remove, `undefined` for no change. */
  choice: string | undefined;
  onChoice: (uploadId: string) => void;
  onBusy: (busy: boolean) => void;
  /** While the form is being saved. */
  locked: boolean;
};

/** Picks one image, uploads it straight away and hands its upload id to the form, which attaches it when saved. */
export function ImagePicker({kind, label, saved, choice, onChoice, onBusy, locked}: Props) {
  const input = useRef<HTMLInputElement>(null);
  const addresses = useRef<string[]>([]);
  const [sending, setSending] = useState<string | null>(null);
  const [uploaded, setUploaded] = useState({id: '', address: ''});
  const [error, setError] = useState('');
  useEffect(() => {
    const made = addresses.current;
    return () => made.forEach((address) => URL.revokeObjectURL(address));
  }, []);

  const current = choice ?? saved;
  const isNew = sending !== null || (choice !== undefined && choice !== '' && choice !== saved);
  const shown = sending ?? (current === '' ? '' : current === uploaded.id ? uploaded.address : savedImage(kind, current));
  const status = sending !== null ? 'Uploading…'
    : choice === undefined || choice === saved ? ''
      : choice === '' ? `The ${kind} will be removed when you save changes.` : 'Uploaded. Save changes to use it.';

  const upload = async (file: File) => {
    const problem = await problemWith(kind, file);
    if (problem) return setError(problem);
    const address = URL.createObjectURL(file);
    addresses.current.push(address);
    setSending(address);
    const result = await performUpload(file, {presign: presignUpload, complete: completeUpload});
    if (!result.ok) return setError(result.code && NOT_AN_IMAGE.has(result.code) ? 'That file is not a JPEG or PNG image. Choose another one.' : result.error);
    setUploaded({id: result.data.id, address});
    onChoice(result.data.id);
  };

  const choose = async (event: ChangeEvent<HTMLInputElement>) => {
    const control = event.currentTarget;
    const file = control.files?.[0];
    if (!file || sending !== null || locked) return;
    setError('');
    onBusy(true);
    try {
      await upload(file);
    } catch {
      setError(FAILED);
    } finally {
      control.value = ''; // so the same file can be chosen again
      setSending(null);
      onBusy(false);
    }
  };

  const remove = () => {
    setError('');
    onChoice('');
    input.current?.focus(); // this button goes away
  };

  const blocked = locked || sending !== null;
  const least = SMALLEST[kind];
  return (
    <div role="group" aria-labelledby={`${kind}-label`} className={styles.field}>
      <span id={`${kind}-label`} className={styles.label}>{label}</span>
      <div className={styles.picker}>
        {shown
          ? <img src={shown} alt={`${isNew ? 'New' : 'Current'} ${kind}`} className={kind === 'logo' ? styles.logoThumb : styles.bannerThumb} />
          : <span aria-hidden="true" className={`${styles.noImage} ${kind === 'logo' ? styles.logoThumb : styles.bannerThumb}`}>No {kind}</span>}
        <div className={styles.pickerButtons}>
          {/* Not `disabled` while busy: that would drop the keyboard focus. */}
          <label className={`ui-btn ui-btn-outline ${styles.choose}`} data-blocked={blocked || undefined}>
            {current ? 'Replace' : 'Upload'}<span className="ui-sr-only"> {kind}</span>
            <input ref={input} type="file" accept=".jpg,.jpeg,.png,image/jpeg,image/png" className={styles.file} aria-disabled={blocked || undefined}
              aria-invalid={error ? true : undefined} aria-describedby={[error && `${kind}-error`, `${kind}-hint`].filter(Boolean).join(' ')}
              onClick={(event) => {if (blocked) event.preventDefault();}} onChange={choose} />
          </label>
          {current && <button type="button" aria-label={`Remove ${kind}`} disabled={blocked} className="ui-btn ui-btn-outline" onClick={remove}>Remove</button>}
        </div>
      </div>
      <p id={`${kind}-hint`} className={styles.quiet}>JPEG or PNG, up to 5 MB, at least {least.width} x {least.height} pixels.</p>
      {sending !== null && <progress aria-label={`Uploading ${kind}`} className={styles.progress} />}
      <p role="status" className={status ? styles.quiet : 'ui-sr-only'}>{status}</p>
      {error && <p id={`${kind}-error`} role="alert" className="ui-field-error">{error}</p>}
    </div>
  );
}
