'use client';
import {useId, useState, type KeyboardEvent} from 'react';
import styles from '../branches/branches.module.css';

export type Choice = {value: string; label: string};

/**
 * A dropdown of branches that can be searched by typing. The chosen value is submitted by a hidden input called `name`.
 * The list is drawn in the page, not floated, so a side panel never cuts it off.
 */
export function BranchSelect({name, label, choices, defaultValue = '', placeholder, required, locked, error, onChange}: {
  name: string;
  label: string;
  choices: Choice[];
  defaultValue?: string;
  placeholder: string;
  required?: boolean;
  /** Shows the value without letting it be changed. */
  locked?: boolean;
  error?: string;
  onChange?: (value: string) => void;
}) {
  const id = useId();
  const [value, setValue] = useState(defaultValue);
  const [typed, setTyped] = useState<string | null>(null);
  const [active, setActive] = useState(0);
  const open = typed !== null;
  const chosen = choices.find((choice) => choice.value === value)?.label ?? '';
  const wanted = (typed ?? '').trim().toLowerCase();
  const found = choices.filter((choice) => choice.label.toLowerCase().includes(wanted));

  const show = () => {
    if (open || locked) return;
    setTyped('');
    setActive(Math.max(0, choices.findIndex((choice) => choice.value === value)));
  };
  const pick = (choice: Choice) => {
    setValue(choice.value);
    setTyped(null);
    onChange?.(choice.value);
  };
  const keys = (event: KeyboardEvent<HTMLInputElement>) => {
    if (event.key === 'ArrowDown' || event.key === 'ArrowUp') {
      event.preventDefault();
      if (!open) return show();
      const step = event.key === 'ArrowDown' ? 1 : -1;
      setActive((at) => (found.length ? (at + step + found.length) % found.length : 0));
    } else if (event.key === 'Enter' && open) {
      event.preventDefault();
      if (found[active]) pick(found[active]);
    } else if (event.key === 'Escape' && open) {
      // Close the list only, not the panel around it.
      event.preventDefault();
      event.stopPropagation();
      setTyped(null);
    }
  };

  return (
    <div className={styles.field}>
      <label htmlFor={id} className={styles.label}>{label}{required && !locked && <span aria-hidden="true" className={styles.required}> *</span>}</label>
      <input
        id={id} type="text" role="combobox" aria-expanded={open} aria-controls={`${id}-list`} aria-autocomplete="list"
        aria-activedescendant={open && found[active] ? `${id}-${active}` : undefined}
        aria-invalid={error ? true : undefined} aria-describedby={error ? `${id}-error` : undefined}
        aria-required={required} readOnly={locked} autoComplete="off" className={styles.input}
        placeholder={open && chosen ? chosen : placeholder} value={open ? typed : chosen}
        onClick={show} onKeyDown={keys} onBlur={() => setTyped(null)}
        onChange={(event) => {if (locked) return; setTyped(event.target.value); setActive(0);}}
      />
      <input type="hidden" name={name} value={value} />
      <ul id={`${id}-list`} role="listbox" aria-label={label} hidden={!open} className={styles.options}>
        {found.map((choice, index) => (
          // Mouse down, so that the choice is made before the input loses focus.
          <li key={choice.value} id={`${id}-${index}`} role="option" aria-selected={choice.value === value} data-active={index === active || undefined}
            onMouseDown={(event) => {event.preventDefault(); pick(choice);}}>{choice.label}</li>
        ))}
        {found.length === 0 && <li className={styles.nothing}>No branches match.</li>}
      </ul>
      {locked && <p className={styles.hint}>This is your branch.</p>}
      {error && <p id={`${id}-error`} className="ui-field-error">{error}</p>}
    </div>
  );
}
