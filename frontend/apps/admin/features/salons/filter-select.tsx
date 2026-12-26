'use client';

import {useState} from 'react';
import {Popover} from '../../components/popover';
import {Chevron} from './icons';
import {optionLabel, type FilterKey, type Option} from './query';
import styles from './tenants.module.css';

type Props = {
  filter: FilterKey;
  label: string;
  any: string;
  multi: boolean;
  searchable: boolean;
  options: Option[];
  selected: string[];
  onChange: (next: string[]) => void;
};

export function FilterSelect(props: Props) {
  const {filter, label, any, selected, options, multi} = props;
  const first = selected.length ? optionLabel(filter, selected[0]!) : any;
  const text = selected.length > 1 ? `${first} +${selected.length - 1}` : first;
  return (
    <div className={styles.field}>
      <span className={styles.fieldLabel}>{label}</span>
      <Popover
        className={selected.length ? `${styles.select} ${styles.selectOn}` : styles.select!}
        label={`${label}: ${text}`}
        height={options.length * 44 + (multi ? 130 : 60)}
        trigger={<><span className={styles.selectText}>{text}</span><Chevron /></>}
      >
        {(close) => <Options {...props} close={close} />}
      </Popover>
    </div>
  );
}

function Options({filter, label, any, multi, searchable, options, selected, onChange, close}: Props & {close: () => void}) {
  const [find, setFind] = useState('');
  const shown = options.filter((option) => optionLabel(filter, option.value).toLowerCase().includes(find.trim().toLowerCase()));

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
              <span>{optionLabel(filter, value)}</span>
              <small>{count}</small>
            </label>
          ) : (
            <button key={value} type="button" className={styles.option} aria-pressed={selected.includes(value)} onClick={() => pick(value)}>
              <span>{optionLabel(filter, value)}</span>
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
