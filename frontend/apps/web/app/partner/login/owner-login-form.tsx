'use client';
import Link from 'next/link';
import {useActionState, useState, type FormEvent} from 'react';
import {signIn} from '../../../lib/actions';
import styles from './sign-in.module.css';

// React resets the form after its action runs, even on a failed sign-in. Keep the typed email as the
// reset value so the owner does not retype it; the password still clears.
function keepEmail(event: FormEvent<HTMLFormElement>) {
  const email = event.currentTarget.elements.namedItem('email') as HTMLInputElement;
  email.defaultValue = email.value;
}

export function OwnerLoginForm() {
  const [error, action, pending] = useActionState(signIn.bind(null, 'TENANT_ADMIN', ''), '');
  const [show, setShow] = useState(false);
  return (
    <form action={action} onSubmit={keepEmail} className={styles.form} noValidate>
      <div className={styles.field}>
        <label htmlFor="owner-email" className={styles.label}>Email or User ID</label>
        <input
          id="owner-email"
          name="email"
          type="text"
          autoCapitalize="none"
          spellCheck={false}
          autoComplete="username"
          required
          placeholder="you@yoursalon.test"
          className={styles.input}
        />
      </div>
      <div className={styles.field}>
        <label htmlFor="owner-password" className={styles.label}>Password</label>
        <div className={styles.pw}>
          <input
            id="owner-password"
            name="password"
            type={show ? 'text' : 'password'}
            autoComplete="current-password"
            required
            placeholder="Your password"
            className={styles.input}
          />
          <button
            type="button"
            className={styles.show}
            aria-controls="owner-password"
            aria-pressed={show}
            onClick={() => setShow((s) => !s)}
          >
            {show ? 'Hide' : 'Show'}
          </button>
        </div>
      </div>
      <p role="alert" className={styles.error}>{error}</p>
      <Link className={styles.forgot} href="/password/forgot">Forgot password?</Link>
      <button disabled={pending} className={styles.submit}>
        {pending ? 'Signing in…' : 'Log in'}
        <span aria-hidden="true" className={styles.arrow}>→</span>
      </button>
    </form>
  );
}
