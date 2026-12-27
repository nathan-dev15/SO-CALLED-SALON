import {PasswordChangedNote} from '../../../features/account/password-changed-note';
import {LoginForm} from '../../../components/login-form';
import styles from './sign-in.module.css';

export const metadata = {title: 'Salon owner sign in'};

export default function Page() {
  return (
    <div className={styles.page}>
      <header className={styles.bar}>
        <svg className={styles.icon} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinejoin="round" aria-hidden="true"><path d="M3 21h18M5 21V9l7-6l7 6v12" /></svg>
        <span>SO-CALLED SALON — owner portal</span>
        <a className={styles.home} href="/">Home</a>
      </header>
      <main className={styles.main}>
        <section className={styles.card}>
          <p className={styles.badge}>Salon owner</p>
          <h1 className={styles.title}>Salon owner sign in</h1>
          <p className={styles.lead}>Manage your salon, team and bookings.</p>
          <PasswordChangedNote />
          <LoginForm role="TENANT_ADMIN" />
        </section>
      </main>
    </div>
  );
}
