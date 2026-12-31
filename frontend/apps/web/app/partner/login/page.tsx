import {PasswordChangedNote} from '../../../features/account/password-changed-note';
import {bookingEnabled} from '../../../features/marketplace/flags';
import {OwnerLoginForm} from './owner-login-form';
import styles from './sign-in.module.css';

export const metadata = {title: 'Salon owner sign in'};

const FEATURES = [
  {
    title: 'Appointments',
    note: 'Every stylist on one calendar',
    path: 'M7 3v3m10-3v3M4 8h16M5 6h14a1 1 0 0 1 1 1v12a1 1 0 0 1-1 1H5a1 1 0 0 1-1-1V7a1 1 0 0 1 1-1Z',
  },
  {
    title: 'Live queue',
    note: 'Walk-ins and online customers together',
    path: 'M12 7v5l3 2M12 21a9 9 0 1 1 0-18 9 9 0 0 1 0 18Z',
  },
  {
    title: 'Services and offers',
    note: 'Your prices, times and discounts',
    path: 'M9 6 4 11l9 9 5-5M14.5 4.5l5 5M8 8h.01',
  },
  {
    title: 'Reports',
    note: 'See how your salon is doing',
    path: 'M4 20V4m16 16H4m4-3V11m4 6V8m4 9v-4',
  },
];

export default function Page() {
  const showCustomer = bookingEnabled();
  return (
    <div className={styles.page}>
      <section className={styles.brand}>
        <div className={styles.brandTop}>
          <span className={styles.logo} aria-hidden="true">S.</span>
          <span className={styles.word}>SO-CALLED.<small>SALON</small></span>
          <span className={styles.forPartners}>for Partners</span>
        </div>
        <h2 className={styles.headline}>Run your whole salon from one place.</h2>
        <ul className={styles.features}>
          {FEATURES.map((f) => (
            <li key={f.title} className={styles.feature}>
              <span className={styles.featIcon} aria-hidden="true">
                <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round"><path d={f.path} /></svg>
              </span>
              <span className={styles.featText}>
                <span className={styles.featTitle}>{f.title}</span>
                <span className={styles.featNote}>{f.note}</span>
              </span>
            </li>
          ))}
        </ul>
      </section>

      <main className={styles.auth}>
        <div className={styles.authInner}>
          <p className={styles.chip}>
            <svg className={styles.chipIcon} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinejoin="round" aria-hidden="true"><path d="M3 21h18M5 21V9l7-6 7 6v12M9 21v-6h6v6" /></svg>
            Partner login
          </p>
          <h1 className={styles.title}>Log in to your salon</h1>
          <p className={styles.lead}>For salon owners and managers. Use your partner email and password.</p>
          <PasswordChangedNote />
          <OwnerLoginForm />

          <div className={styles.callout}>
            <span className={styles.calloutText}>
              <strong>New to SO-CALLED?</strong>
              <span>List your salon and start taking bookings.</span>
            </span>
            <a className={styles.register} href="/for-salons">Register your salon</a>
          </div>

          <hr className={styles.rule} />
          <p className={styles.switch}>
            Not your login?{' '}
            {showCustomer && (
              <>
                <a className={styles.switchLink} href="/login">Customer login</a>
                <span className={styles.dot} aria-hidden="true"> · </span>
              </>
            )}
            <a className={styles.switchLink} href="/stylist/login">Stylist login</a>
          </p>
        </div>
      </main>
    </div>
  );
}
