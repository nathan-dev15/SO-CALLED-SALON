'use client';
import {useEffect, useRef, useState, useTransition, type FormEvent, type ReactNode} from 'react';
import {unstable_rethrow} from 'next/navigation';
import {saveShopProfile} from './actions';
import {ImagePicker} from './image-picker';
import {CHECK_FIELDS, checkChanges, means, onlyChanged, shownValue, unsaved, type Category, type FieldErrors, type FieldName, type SaveResult, type ShopProfile} from './model';
import styles from './shop-profile.module.css';

type TextName = 'name' | 'address' | 'area' | 'city' | 'state' | 'postal_code' | 'phone' | 'chairs' | 'description';
type TextField = {name: TextName; label: string; type?: string; inputMode?: 'numeric'; autoComplete?: string; required?: boolean};

const BASICS: TextField[] = [{name: 'name', label: 'Shop name', autoComplete: 'organization', required: true}];
const LOCATION: TextField[] = [
  {name: 'address', label: 'Address', autoComplete: 'street-address'},
  {name: 'area', label: 'Area'},
  {name: 'city', label: 'City', autoComplete: 'address-level2'},
  {name: 'state', label: 'State', autoComplete: 'address-level1'},
  {name: 'postal_code', label: 'PIN code', inputMode: 'numeric', autoComplete: 'postal-code'},
  {name: 'phone', label: 'Phone', type: 'tel', autoComplete: 'tel', required: true},
];
// Text, not type=number: a number box reports a wrong entry as empty, which here means "not stated".
const CAPACITY: TextField[] = [{name: 'chairs', label: 'Available chairs', inputMode: 'numeric'}];
/** The order on the page, so the first wrong field takes the focus. */
const ORDER: FieldName[] = ['name', 'category_id', 'description', 'address', 'area', 'city', 'state', 'postal_code', 'phone', 'chairs'];
const NOTHING: SaveResult = {ok: true, message: ''};

function Field({name, label, error, hint, children}: {name: string; label: string; error?: string; hint?: string; children: ReactNode}) {
  return (
    <div className={styles.field}>
      <label htmlFor={`shop-${name}`} className={styles.label}>{label}</label>
      {children}
      {hint && <p id={`shop-${name}-hint`} className={styles.quiet}>{hint}</p>}
      {error && <p id={`shop-${name}-error`} className="ui-field-error">{error}</p>}
    </div>
  );
}

/** The business details, edited in place. Only what changed is sent, and a failed save keeps what was typed. */
export function ShopProfileForm({profile, categories}: {profile: ShopProfile; categories: Category[] | null}) {
  const form = useRef<HTMLFormElement>(null);
  const saveRef = useRef<HTMLButtonElement>(null);
  const focusError = useRef(false);
  const focusSave = useRef(false);
  const [pending, startSaving] = useTransition();
  const [result, setResult] = useState(NOTHING);
  const [errors, setErrors] = useState<FieldErrors>({});
  const [logo, setLogo] = useState<string>();
  const [banner, setBanner] = useState<string>();
  const [logoBusy, setLogoBusy] = useState(false);
  const [bannerBusy, setBannerBusy] = useState(false);
  const [descLength, setDescLength] = useState([...profile.description].length);
  const [changeCount, setChangeCount] = useState(0);
  const [pickerKey, setPickerKey] = useState(0);
  const uploading = logoBusy || bannerBusy;
  // The profile the boxes were filled from. A change is what differs from this.
  const filledFrom = useRef(profile);

  const recount = () => {
    const typed: Partial<Record<FieldName, string>> = {};
    for (const name of ORDER) {
      const control = form.current?.elements.namedItem(name);
      if (control instanceof HTMLInputElement || control instanceof HTMLSelectElement || control instanceof HTMLTextAreaElement) {
        typed[name] = control.value;
      }
    }
    if (logo !== undefined) typed.logo_upload_id = logo;
    if (banner !== undefined) typed.banner_upload_id = banner;
    setChangeCount(unsaved(typed, filledFrom.current).length);
  };

  const formEdit = () => {
    recount();
    if (result.ok && result.message) setResult(NOTHING);
  };

  const discard = () => {
    for (const name of ORDER) {
      const control = form.current?.elements.namedItem(name);
      if (control instanceof HTMLInputElement || control instanceof HTMLSelectElement || control instanceof HTMLTextAreaElement) {
        control.value = shownValue(filledFrom.current, name);
      }
    }
    setErrors({});
    setResult(NOTHING);
    setLogo(undefined);
    setBanner(undefined);
    setPickerKey((k) => k + 1);
    setChangeCount(0);
    setDescLength([...filledFrom.current.description].length);
  };

  // The page brings the latest profile after a save, which may hold changes made elsewhere. A box nobody
  // has touched takes the new value, so that a later save cannot put the old one back.
  useEffect(() => {
    const before = filledFrom.current;
    for (const name of ORDER) {
      const control = form.current?.elements.namedItem(name);
      if (!(control instanceof HTMLInputElement || control instanceof HTMLSelectElement || control instanceof HTMLTextAreaElement)) continue;
      if (control.value === shownValue(before, name) || means(control.value, profile, name)) control.value = shownValue(profile, name);
    }
    filledFrom.current = profile;
    const desc = form.current?.elements.namedItem('description');
    if (desc instanceof HTMLTextAreaElement) setDescLength([...desc.value].length);
    recount();
  }, [profile]);

  // After the messages are on the page, so that the focused field is read out with its own.
  useEffect(() => {
    if (!focusError.current) return;
    focusError.current = false;
    const first = ORDER.find((name) => errors[name]);
    const control = first && form.current?.elements.namedItem(first);
    if (control instanceof HTMLElement) control.focus();
  }, [errors]);

  useEffect(() => { recount(); }, [logo, banner]);

  useEffect(() => {
    if (!focusSave.current) return;
    focusSave.current = false;
    saveRef.current?.focus();
  }, [result]);

  const refuse = (refusal: SaveResult) => {
    focusError.current = true;
    setErrors(refusal.errors ?? {});
    setResult(refusal);
  };

  const submit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (uploading || pending) return;
    const typed = Object.fromEntries(new FormData(event.currentTarget));
    // A shop without a category may keep it that way; there is no id to send.
    if (typed.category_id === '') delete typed.category_id;
    const checked = checkChanges({
      ...typed,
      ...(logo === undefined ? {} : {logo_upload_id: logo}),
      ...(banner === undefined ? {} : {banner_upload_id: banner}),
    });
    if (!checked.ok) return refuse({ok: false, message: CHECK_FIELDS, errors: checked.errors});
    setErrors({});
    const changes = onlyChanged(checked.changes, filledFrom.current);
    if (!Object.keys(changes).length) return setResult({ok: true, message: 'There are no changes to save.'});
    setResult(NOTHING);
    startSaving(async () => {
      let saved: SaveResult;
      try {
        saved = await saveShopProfile(profile.id, changes);
      } catch (error) {
        unstable_rethrow(error); // Next.js's own "not found" and "redirect"
        saved = {ok: false, message: 'Your changes could not be saved. Check your connection and try again.'};
      }
      startSaving(() => {
        if (!saved.ok) return refuse(saved);
        focusSave.current = true;
        setResult(saved);
        setLogo(undefined);
        setBanner(undefined);
      });
    });
  };

  const attributes = (name: FieldName, hint = false) => ({
    id: `shop-${name}`,
    name,
    className: styles.input,
    'aria-invalid': errors[name] ? true : undefined,
    'aria-describedby': [errors[name] && `shop-${name}-error`, hint && `shop-${name}-hint`].filter(Boolean).join(' ') || undefined,
    onChange: () => {if (errors[name]) setErrors(({[name]: _fixed, ...rest}) => rest);},
    onBlur: (event: {currentTarget: {value: string}}) => {
      const value = event.currentTarget.value;
      if (name === 'category_id' && value === '') return;
      const checked = checkChanges({[name]: value});
      if (!checked.ok && checked.errors[name]) {
        setErrors((prev) => ({...prev, [name]: checked.errors[name]}));
      } else if (errors[name]) {
        setErrors(({[name]: _cleared, ...rest}) => rest);
      }
    },
  });
  const saved = (name: TextName) => (name === 'chairs' ? (profile.chairs ? String(profile.chairs) : '') : profile[name]);
  const textField = ({name, label, ...rest}: TextField) => (
    <Field key={name} name={name} label={label} error={errors[name]}>
      <input type="text" {...rest} {...attributes(name)} defaultValue={saved(name)} />
    </Field>
  );
  const retired = categories && profile.category_id && !categories.some((category) => category.id === profile.category_id);

  return (
    <form ref={form} noValidate onSubmit={submit} onInput={formEdit} onChange={formEdit} aria-label="Business details" className={styles.details}>
      <section className={`ui-card ${styles.section}`}>
        <h2 className={styles.cardTitle}>Photos</h2>
        <ImagePicker key={`banner-${pickerKey}`} kind="banner" label="Banner" saved={profile.banner_upload_id} choice={banner} onChoice={setBanner} onBusy={setBannerBusy} locked={pending} />
        <ImagePicker key={`logo-${pickerKey}`} kind="logo" label="Logo" saved={profile.logo_upload_id} choice={logo} onChoice={setLogo} onBusy={setLogoBusy} locked={pending} />
      </section>
      <section className={`ui-card ${styles.section}`}>
        <h2 className={styles.cardTitle}>Basics</h2>
        {BASICS.map(textField)}
        {categories
          ? (
            <Field name="category_id" label="Category" error={errors.category_id}>
              <select {...attributes('category_id')} defaultValue={profile.category_id}>
                {!profile.category_id && <option value="">Choose a category</option>}
                {retired && <option value={profile.category_id}>{profile.category} (no longer offered)</option>}
                {categories.map((category) => <option key={category.id} value={category.id}>{category.name}</option>)}
              </select>
            </Field>
          )
          : (
            <Field name="category" label="Category" hint="The category cannot be changed right now.">
              <input id="shop-category" type="text" readOnly value={profile.category || 'Not chosen'} aria-describedby="shop-category-hint" className={styles.input} />
            </Field>
          )}
        <Field name="description" label="Description" error={errors.description} hint={`${descLength} / 500`}>
          <textarea rows={4} {...attributes('description', true)} defaultValue={profile.description}
            onInput={(e) => setDescLength([...e.currentTarget.value].length)} />
        </Field>
      </section>
      <section className={`ui-card ${styles.section}`}>
        <h2 className={styles.cardTitle}>Location and contact</h2>
        {LOCATION.map(textField)}
      </section>
      <section className={`ui-card ${styles.section}`}>
        <h2 className={styles.cardTitle}>Capacity</h2>
        {CAPACITY.map(textField)}
      </section>
      <div className={styles.bar}>
        <p className={styles.quiet}>{changeCount === 0 ? 'No unsaved changes' : changeCount === 1 ? '1 unsaved change' : `${changeCount} unsaved changes`}</p>
        <button type="button" disabled={changeCount === 0 || uploading} className="ui-btn ui-btn-outline" onClick={discard}>Discard</button>
        <button ref={saveRef} type="submit" aria-disabled={pending || uploading || undefined} className="ui-btn ui-btn-primary">{pending ? 'Saving…' : 'Save changes'}</button>
        <p role="status" className={result.ok && result.message ? styles.saved : 'ui-sr-only'}>{result.ok ? result.message : ''}</p>
        {!result.ok && (
          <p role="alert" className="ui-field-error">
            {result.message}
            {result.signIn && <> <a href="/partner/login" target="_blank" rel="noopener">Sign in again (opens in a new tab)</a>, then press Save changes.</>}
          </p>
        )}
      </div>
    </form>
  );
}
