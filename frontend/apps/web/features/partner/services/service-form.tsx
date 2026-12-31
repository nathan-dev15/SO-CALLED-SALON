'use client';
import {useEffect, useRef, useState, useTransition, type FormEvent, type ReactNode} from 'react';
import {unstable_rethrow} from 'next/navigation';
import fieldStyles from '../shop-profile/shop-profile.module.css';
import {addService, saveService} from './actions';
import {CHECK_FIELDS, checkNew, GROUPS, onlyChanged, stylistIds, type Choices, type FieldErrors, type FieldName, type SaveResult, type Service} from './model';
import styles from './services.module.css';

/** The order on the form, so the first wrong field takes the focus. */
const ORDER: FieldName[] = ['name', 'category', 'price', 'duration_minutes', 'customer_group'];
const NOTHING: SaveResult = {ok: true, message: ''};
const LOST: SaveResult = {ok: false, message: 'This could not be saved. Check your connection and try again.'};

/** Runs one save at a time. The ref is set in the press itself: a second press in the same tick comes before the button is drawn disabled. */
export function useOneAtATime() {
  const [pending, start] = useTransition();
  const running = useRef(false);
  const run = (send: () => Promise<SaveResult>, done: (result: SaveResult) => void) => {
    if (running.current) return;
    running.current = true;
    start(async () => {
      let result = LOST;
      try {
        result = await send();
      } catch (error) {
        unstable_rethrow(error); // Next.js's own "not found" and "redirect"
      } finally {
        running.current = false;
      }
      start(() => done(result));
    });
  };
  return {pending, run};
}

function Field({id, label, error, children}: {id: string; label: string; error?: string | undefined; children: ReactNode}) {
  return (
    <div className={fieldStyles.field}>
      <label htmlFor={id} className={fieldStyles.label}>{label}</label>
      {children}
      {error && <p id={`${id}-error`} className="ui-field-error">{error}</p>}
    </div>
  );
}

/** Adds a service, or edits the one given. A failed save keeps what was typed. */
export function ServiceForm({service, choices, onSaved}: {service?: Service; choices: Choices; onSaved: (message: string) => void}) {
  const form = useRef<HTMLFormElement>(null);
  const focusError = useRef(false);
  const {pending, run} = useOneAtATime();
  const [result, setResult] = useState(NOTHING);
  const [errors, setErrors] = useState<FieldErrors>({});
  // A new service starts with everyone, as the backend does.
  const [chosen, setChosen] = useState(() => new Set(service ? stylistIds(service) : choices.stylists.map(({id}) => id)));

  // After the messages are on the page, so that the focused field is read out with its own.
  useEffect(() => {
    if (!focusError.current) return;
    focusError.current = false;
    const first = ORDER.find((name) => errors[name]);
    const control = first && form.current?.elements.namedItem(first);
    if (control instanceof HTMLElement) control.focus();
  }, [errors]);

  const refuse = (refusal: SaveResult) => {
    focusError.current = true;
    setErrors(refusal.errors ?? {});
    setResult(refusal);
  };

  const submit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const typed = new FormData(event.currentTarget);
    const checked = checkNew({...Object.fromEntries(ORDER.map((name) => [name, typed.get(name)])), stylist_ids: choices.stylists.map(({id}) => id).filter((id) => chosen.has(id))});
    if (!checked.ok) return refuse({ok: false, message: CHECK_FIELDS, errors: checked.errors});
    setErrors({});
    const changes = service && onlyChanged(checked.values, service);
    if (changes && !Object.keys(changes).length) return setResult({ok: true, message: 'There are no changes to save.'});
    setResult(NOTHING);
    run(() => (service ? saveService(service.id, changes) : addService(checked.values)), (saved) => (saved.ok ? onSaved(saved.message) : refuse(saved)));
  };

  const attributes = (name: FieldName) => ({
    id: `service-${name}`,
    name,
    className: fieldStyles.input,
    'aria-invalid': errors[name] ? true : undefined,
    'aria-describedby': errors[name] ? `service-${name}-error` : undefined,
    onChange: () => {if (errors[name]) setErrors(({[name]: _fixed, ...rest}) => rest);},
  });
  const toggle = (id: string) => setChosen((before) => {
    const next = new Set(before);
    if (!next.delete(id)) next.add(id);
    return next;
  });
  const everyone = choices.stylists.every(({id}) => chosen.has(id));
  const category = service?.category ?? '';
  const retired = category !== '' && !choices.categories.includes(category);

  return (
    <form ref={form} noValidate onSubmit={submit} aria-label={service ? `Edit ${service.name}` : 'Add service'} className={styles.form}>
      <Field id="service-name" label="Service name" error={errors.name}>
        <input type="text" {...attributes('name')} required defaultValue={service?.name} autoComplete="off" />
      </Field>
      <Field id="service-category" label="Category" error={errors.category}>
        <select {...attributes('category')} required defaultValue={category}>
          {!category && <option value="">Choose a category</option>}
          {retired && <option value={category}>{category} (no longer offered)</option>}
          {choices.categories.map((name) => <option key={name}>{name}</option>)}
        </select>
      </Field>
      <div className={styles.pair}>
        <Field id="service-price" label="Price (₹)" error={errors.price}>
          <input type="text" inputMode="decimal" {...attributes('price')} required defaultValue={service?.price} autoComplete="off" />
        </Field>
        <Field id="service-duration_minutes" label="Duration (minutes)" error={errors.duration_minutes}>
          <input type="text" inputMode="numeric" {...attributes('duration_minutes')} required defaultValue={service?.duration_minutes} autoComplete="off" />
        </Field>
      </div>
      <Field id="service-customer_group" label="Customer group" error={errors.customer_group}>
        <select {...attributes('customer_group')} defaultValue={service?.customer_group ?? 'everyone'}>
          {Object.entries(GROUPS).map(([value, label]) => <option key={value} value={value}>{label}</option>)}
        </select>
      </Field>
      <fieldset className={styles.stylists}>
        <legend className={fieldStyles.label}>Stylists who do this service</legend>
        {choices.stylists.length > 1 && (
          <label className={styles.stylist}>
            <input type="checkbox" checked={everyone} onChange={() => setChosen(new Set(everyone ? [] : choices.stylists.map(({id}) => id)))} />
            <span>All stylists</span>
          </label>
        )}
        {choices.stylists.map(({id, name}) => (
          <label key={id} className={styles.stylist}>
            <input type="checkbox" checked={chosen.has(id)} onChange={() => toggle(id)} />
            <span>{name}</span>
          </label>
        ))}
        {choices.stylists.length === 0
          ? <p className={fieldStyles.quiet}>You have no stylists yet. New stylists do every service until you change it.</p>
          : !choices.stylists.some(({id}) => chosen.has(id)) && <p className={fieldStyles.quiet}>Nobody is chosen, so customers cannot book this service.</p>}
      </fieldset>
      <button disabled={pending} className="ui-btn ui-btn-primary">{pending ? 'Saving…' : service ? 'Save changes' : 'Add service'}</button>
      <p role="status" className={result.ok ? fieldStyles.quiet : styles.refused}>{result.message}</p>
    </form>
  );
}
