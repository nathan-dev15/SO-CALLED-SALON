'use client';
import {startTransition, useActionState, useState, type ChangeEvent, type FormEvent} from 'react';
import {StatusBadge, type Mutation, type RecordRow} from '@salon/ui';
import {completeUpload, presignUpload} from '../uploads/actions';
import {performUpload} from '../uploads/upload-client';
import styles from './settings.module.css';

const HEX = /^#?([0-9a-fA-F]{3}|[0-9a-fA-F]{6})$/;

/**
 * The Super-Admin-managed home-page group, saved through the same path as the two-field settings form (a PATCH of
 * the `platform` row). The accent colour is validated as a 3- or 6-digit hex before the save runs; the promo
 * banner uses the shared uploads flow (presign -> POST to storage -> complete) and stores the returned upload id,
 * shown back via `/public/uploads/{id}` with a Remove that clears it. No inline styles: the CSP forbids them.
 */
export function HomeSettings({row, action}: {row: RecordRow; action: Mutation}) {
  const value = (key: string) => String(row.values[key] ?? '');
  const [message, submit, pending] = useActionState(action, '');
  const [bannerId, setBannerId] = useState(value('home_promo_banner_upload_id'));
  const [accentError, setAccentError] = useState('');
  const [uploadStatus, setUploadStatus] = useState('');
  const [uploading, setUploading] = useState(false);

  const save = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    const accent = String(data.get('home_theme_accent') ?? '').trim();
    if (!HEX.test(accent)) {
      setAccentError('Enter a 3- or 6-digit hex colour, for example #d9f76e.');
      return;
    }
    setAccentError('');
    startTransition(() => submit(data));
  };

  async function onPick(event: ChangeEvent<HTMLInputElement>) {
    const file = event.target.files?.[0];
    if (!file) return;
    setUploading(true);
    setUploadStatus('Uploading…');
    const result = await performUpload(file, {presign: presignUpload, complete: completeUpload});
    setUploading(false);
    event.target.value = '';
    if (result.ok) {
      setBannerId(result.data.id);
      setUploadStatus('Uploaded. Save to publish it.');
    } else {
      setUploadStatus(result.error);
    }
  }

  const hero = value('home_hero_style');
  const heroValue = hero === 'light' || hero === 'dark' ? hero : '';

  return (
    <form onSubmit={save} aria-label="Home page" className={styles.card}>
      <div>
        <h2 className={styles.cardTitle}>Home page</h2>
        <p className="ui-muted">How your public home page looks to visitors.</p>
      </div>

      <div className="grid gap-1">
        <label htmlFor="home_snow_enabled" className="flex items-center gap-3 font-bold">
          <input id="home_snow_enabled" name="home_snow_enabled" type="checkbox" defaultChecked={row.values.home_snow_enabled === true} />
          Snow effect
        </label>
        <span className="ui-muted">Show falling snow across the public home page.</span>
      </div>

      <div className="grid gap-1">
        <label htmlFor="home_theme_accent" className="font-bold">Accent colour</label>
        <span id="accent-help" className="ui-muted">A 3- or 6-digit hex colour, for example #d9f76e.</span>
        <input id="home_theme_accent" name="home_theme_accent" aria-describedby="accent-help" type="text" maxLength={7} defaultValue={value('home_theme_accent')} className="ui-chip" />
        {accentError && <span role="alert" className="ui-pill-bad">{accentError}</span>}
      </div>

      <div className="grid gap-1">
        <label htmlFor="home_hero_style" className="font-bold">Hero style</label>
        <span id="hero-help" className="ui-muted">How the top of the home page is drawn.</span>
        <select id="home_hero_style" name="home_hero_style" aria-describedby="hero-help" defaultValue={heroValue} required className="ui-chip">
          <option value="" disabled>Choose a style…</option>
          <option value="light">Light</option>
          <option value="dark">Dark</option>
        </select>
      </div>

      <div className="grid gap-1">
        <span className="font-bold">Promo banner</span>
        <span id="banner-help" className="ui-muted">A JPEG or PNG up to 5 MB, shown across the home page.</span>
        <input type="hidden" name="home_promo_banner_upload_id" value={bannerId} readOnly />
        <div className="flex items-center gap-3">
          <StatusBadge label={bannerId ? 'Banner set' : 'No banner'} tone={bannerId ? 'ok' : 'muted'} dot />
          {bannerId && (
            <button type="button" className="ui-btn ui-btn-outline" onClick={() => { setBannerId(''); setUploadStatus('Banner cleared. Save to remove it.'); }}>Remove</button>
          )}
        </div>
        {bannerId && <img src={`/public/uploads/${bannerId}`} alt="Current promo banner" className="mt-2 max-h-40 w-auto rounded-xl border border-[color:var(--line)]" />}
        <label className="mt-2 grid gap-1 text-sm">Upload a new banner
          <input type="file" accept=".jpg,.jpeg,.png,image/jpeg,image/png" disabled={uploading} aria-describedby="banner-help" onChange={onPick} className="ui-chip" />
        </label>
        {uploadStatus && <p role="status">{uploadStatus}</p>}
      </div>

      <div className={styles.footer}>
        <button disabled={pending || uploading} className={`ui-btn ui-btn-primary ${styles.save}`}>{pending ? 'Saving…' : 'Save home page'}</button>
      </div>
      <p role="status">{message}</p>
    </form>
  );
}
