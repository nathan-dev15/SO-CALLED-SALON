'use client';

import Link from 'next/link';
import {useFormStatus} from 'react-dom';
import {Popover} from '../popover';
import styles from './console.module.css';

export type ConsoleUser = {name: string; email?: string; image?: string};

export function ProfileMenu({user, signOut, accountHref}: {user: ConsoleUser; signOut: () => Promise<void>; accountHref?: string | undefined}) {
  return (
    <Popover className={styles.profile!} label="Account menu" width={260} height={210} align="right"
      trigger={
        <>
          <Avatar user={user} size={styles.avatarSmall} />
          <span className={styles.profileName}>{user.name}</span>
          <svg aria-hidden="true" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.4" strokeLinecap="round" strokeLinejoin="round">
            <path d="M6 9l6 6 6-6" />
          </svg>
        </>
      }>
      {(close) => (
        <div className={styles.menu}>
          <div className={styles.person}>
            <Avatar user={user} size={styles.avatarLarge} />
            <div>
              <strong>{user.name}</strong>
              {user.email && <span>{user.email}</span>}
            </div>
          </div>
          {accountHref && (
            <Link href={accountHref} prefetch={false} className={styles.menuItem} onClick={close}>
              <MenuIcon d="M12 11a4 4 0 1 0 0-8a4 4 0 0 0 0 8M4.5 21a7.5 7.5 0 0 1 15 0" />
              My profile
            </Link>
          )}
          <form action={signOut} className={styles.signOut}>
            <SignOutButton />
          </form>
        </div>
      )}
    </Popover>
  );
}

/** Disabled while signing out, so a second click does not send it again. */
function SignOutButton() {
  const {pending} = useFormStatus();
  return (
    <button type="submit" className={styles.menuItem} disabled={pending}>
      <MenuIcon d="M10 4H5v16h5M15 8l4 4-4 4M19 12H9.5" />
      {pending ? 'Signing out…' : 'Sign out'}
    </button>
  );
}

function Avatar({user, size}: {user: ConsoleUser; size: string | undefined}) {
  // Shows initials when there is no picture.
  const initials = user.name.split(/\s+/).filter(Boolean).slice(0, 2).map((word) => word[0]!.toUpperCase()).join('');
  return (
    <span className={`${styles.avatar} ${size}`} aria-hidden="true">
      {/* eslint-disable-next-line @next/next/no-img-element */}
      {user.image ? <img src={user.image} alt="" /> : initials}
    </span>
  );
}

function MenuIcon({d}: {d: string}) {
  return (
    <svg aria-hidden="true" width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
      <path d={d} />
    </svg>
  );
}
