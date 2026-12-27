'use client';

import {useState} from 'react';
import {Popover} from '@salon/ui/popover';
import {Chevron} from './icons';
import type {Option} from './query';
import styles from '@salon/ui/list.module.css';

type Props = {
  /** What a value is called on screen. */
  text: (value: string) => string;
  label: string;
  any: string;
  multi: boolean;
  searchable: boolean;
  options: Option[];
  selected: string[];
  onChange: (next: string[]) => void;
};

export function FilterSelect(props: Props) {
  const {label, any, selected, options, multi} = props;
  const first = selected.length ? props.text(selected[0]!) : any;
  const chosen = selected.length > 1 ? `${first} +${selected.length - 1}` : first;
  return (
    <div className={styles.field}>
      <span className={styles.fieldLabel}>{label}</span>
      <Popover
        className={selected.length ? `${styles.select} ${styles.selectOn}` : styles.select!}
        label={`${label}: ${chosen}`}
        height={options.length * 44 + (multi ? 130 : 60)}
        trigger={<><span className={styles.selectText}>{chosen}</span><Chevron /></>}
      >
        {(close) => <Options {...props} close={close} />}
      </Popover>
    </div>
  );
}

function Options({text, label, any, multi, searchable, options, selected, onChange, close}: Props & {close: () => void}) {
  const [find, setFind] = useState('');
  const shown = options.filter((option) => text(option.value).toLowerCase().includes(find.trim().toLowerCase()));

  // `null` is "any": an empty string is a real choice, the salons with no plan.
  function pick(value: string | null) {
    if (value === null) onChange([]);
    else if (multi) onChange(selected.includes(value) ? selected.filter((item) => item !== value) : [...selected, value]);
    else onChange([value]);
    if (!multi) close();
  }

  return (
    <>
      {searchable && (
        <input className={styles.find} value={find} onChange={(event) => setFind(event.target.value)}
          placeholder={`Find a ${label.toLowerCase()}`} aria-label={`Find a ${label.toLowerCase()}`} />
      )}
      <div className={styles.options}>
        {!multi && (
          <button type="button" className={styles.option} aria-pressed={!selected.length} onClick={() => pick(null)}>
            <span>{any}</span>
          </button>
        )}
        {shown.map(({value, count}) =>
          multi ? (
            <label key={value} className={styles.option}>
              <input type="checkbox" checked={selected.includes(value)} onChange={() => pick(value)} />
              <span>{text(value)}</span>
              <small>{count}</small>
            </label>
          ) : (
            <button key={value} type="button" className={styles.option} aria-pressed={selected.includes(value)} onClick={() => pick(value)}>
              <span>{text(value)}</span>
              <small>{count}</small>
            </button>
          ),
        )}
        {!shown.length && <p className={styles.nothing}>Nothing found</p>}
      </div>
      {multi && (
        <div className={styles.popoverFoot}>
          <button type="button" className={styles.textButton} onClick={() => onChange([])}>Clear</button>
          <button type="button" className={styles.primary} onClick={close}>Done</button>
        </div>
      )}
    </>
  );
}
