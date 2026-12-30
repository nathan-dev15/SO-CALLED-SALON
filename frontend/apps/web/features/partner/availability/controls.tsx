import type {ReactNode} from 'react';
import {formatTime} from '../calendar/dates';
import {shortDate} from './schedule';
import type {Problem} from './useAvailability';
import styles from './controls.module.css';

export function Segmented<T extends string>({label, options, value, onChange, className = ''}: {label: string; options: {id: T; name: string}[]; value: T; onChange: (id: T) => void; className?: string}) {
  return (
    <div role="group" aria-label={label} className={`${styles.segmented} ${className}`}>
      {options.map((option) => (
        <button key={option.id} type="button" aria-pressed={option.id === value} onClick={() => onChange(option.id)}>{option.name}</button>
      ))}
    </div>
  );
}

export function Switch({id, checked, disabled, onChange}: {id: string; checked: boolean; disabled?: boolean; onChange: () => void}) {
  return <input id={id} type="checkbox" role="switch" className={styles.switch} checked={checked} disabled={disabled} onChange={onChange} />;
}

export function Chip({pressed, onClick, children, className = ''}: {pressed: boolean; onClick: () => void; children: ReactNode; className?: string}) {
  return <button type="button" className={`${styles.chip} ${className}`} aria-pressed={pressed} onClick={onClick}>{children}</button>;
}

/** Why something was not saved: a sentence, and the appointments in the way. */
export function ProblemNote({message, signIn, conflicts = []}: {message: string; signIn?: boolean; conflicts?: Problem['conflicts']}) {
  return (
    <div role="alert" className={styles.problem}>
      {message}
      {/* A new tab, so that what was typed here stays. */}
      {signIn && <> <a className="underline" href="/partner/login" target="_blank" rel="noopener">Sign in again (opens in a new tab)</a>, then try again.</>}
      {conflicts.map((b) => (
        <span key={b.id} className="block font-medium">{b.customer}, {shortDate(b.date)}, {formatTime(b.start)} to {formatTime(b.end)}</span>
      ))}
    </div>
  );
}
