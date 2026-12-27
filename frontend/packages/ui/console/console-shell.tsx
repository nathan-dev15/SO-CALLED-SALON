'use client';

import Link, {useLinkStatus} from 'next/link';
import {usePathname} from 'next/navigation';
import {useEffect, useRef, useState, type ReactNode} from 'react';
import styles from './console.module.css';
import type {NavGroup} from './nav-types';
import {ProfileMenu, type ConsoleUser} from './profile-menu';

/** One path per released screen. A slug with none falls back to the tenants mark rather than crash. */
const ICONS: Record<string, string> = {
  salon: 'M3 21h18M5 21V9l7-6l7 6v12M10 21v-6h4v6',
  branches: 'M12 21s7-6.2 7-11a7 7 0 1 0-14 0c0 4.8 7 11 7 11M12 12.5a2.5 2.5 0 1 0 0-5a2.5 2.5 0 0 0 0 5',
  services: 'M4 6h16M4 12h16M4 18h10',
  'working-hours': 'M12 21a9 9 0 1 0 0-18a9 9 0 0 0 0 18M12 7v5l3 2',
  holidays: 'M12 3v2M12 19v2M3 12h2M19 12h2M12 16a4 4 0 1 0 0-8a4 4 0 0 0 0 8',
  'stylist-day-off': 'M4 6h16v14H4zM4 10.5h16M8.5 3v5M15.5 3v5M9 13.5l6 4M15 13.5l-6 4',
  customers: 'M9 11a3.5 3.5 0 1 0 0-7a3.5 3.5 0 0 0 0 7M3 20v-1.5a5 5 0 0 1 5-5h2a5 5 0 0 1 5 5V20M19 8v6M16 11h6',
  subscriptions: 'M3 6h18v12H3zM3 10.5h18M6.5 15h4',
  calendar: 'M4 6h16v14H4zM4 10.5h16M8.5 3v5M15.5 3v5M8 14.5h3v3H8z',
  'stylist-calendar': 'M4 6h16v14H4zM4 10.5h16M8.5 3v5M15.5 3v5M14 14.5h3v3h-3z',
  dashboard: 'M4 4h6v7H4zM14 4h6v4h-6zM14 12h6v8h-6zM4 15h6v5H4z',
  tenants: 'M4 4h16v6H4zM5 10v10h14V10M10 20v-5h4v5',
  categories: 'M3 12V4h8l9.5 9.5-7.5 7.5zM7.5 8.5h.01',
  appointments: 'M4 6h16v14H4zM4 10.5h16M8.5 3v5M15.5 3v5',
  users: 'M9 11a3.5 3.5 0 1 0 0-7a3.5 3.5 0 0 0 0 7M3 20v-1.5a5 5 0 0 1 5-5h2a5 5 0 0 1 5 5V20M16 4.3a3.5 3.5 0 0 1 0 6.5M18 14a5 5 0 0 1 3 4.5V20',
  stylists: 'M6 9a3 3 0 1 0 0-6a3 3 0 0 0 0 6M6 21a3 3 0 1 0 0-6a3 3 0 0 0 0 6M20 4L8.1 15.9M14.5 14.5L20 20M8.1 8.1L12 12',
  plans: 'M3 6h18v12H3zM3 10.5h18M6.5 15h4',
  fees: 'M7 5h10M7 9h10M7 5c7 0 7 9 0 9l7 6',
  rewards: 'M4 9h16v4H4zM5 13v8h14v-8M12 9v12M12 9C7 9 6 3 9 3s3 6 3 6s0-6 3-6s2 6-3 6',
  memberships: 'M3 5h18v14H3zM8.5 11a2 2 0 1 0 0-4a2 2 0 0 0 0 4M5.5 16a3 3 0 0 1 6 0M14 10h4M14 14h4',
  offers: 'M19 5L5 19M7.5 9.5a2 2 0 1 0 0-4a2 2 0 0 0 0 4M16.5 18.5a2 2 0 1 0 0-4a2 2 0 0 0 0 4',
  'salon-offers': 'M5 3h14v18l-2.3-1.5L14.3 21L12 19.5L9.7 21l-2.4-1.5L5 21zM8.5 8h7M8.5 12h7',
  campaigns: 'M3 10v4h4l9 5V5L7 10zM19.5 9a4 4 0 0 1 0 6M7 14l1.5 6H11',
  reviews: 'M12 3l2.7 5.6l6.1.9l-4.4 4.3l1 6.1L12 17l-5.4 2.9l1-6.1L3.2 9.5l6.1-.9z',
  reports: 'M5 20v-8M12 20V5M19 20v-5M3 20h18',
  notifications: 'M18 9a6 6 0 0 0-12 0c0 6-3 7-3 7h18s-3-1-3-7M10 20h4',
  menus: 'M9 6h11M9 12h11M9 18h11M4.5 6h.01M4.5 12h.01M4.5 18h.01',
  'tenant-categories': 'M4 5h7v6H4zM13 5h7v6h-7zM4 13h7v6H4zM13 13h7v6h-7z',
  audit: 'M12 3L5 5.6v5.8c0 4.2 2.9 7.9 7 9.1c4.1-1.2 7-4.9 7-9.1V5.6zM9 12l2.2 2.3L15.3 10',
  settings: 'M12 15.2a3.2 3.2 0 1 0 0-6.4a3.2 3.2 0 0 0 0 6.4M12 2.5v2.8M12 18.7v2.8M21.5 12h-2.8M5.3 12H2.5M18.7 5.3l-2 2M7.3 16.7l-2 2M18.7 18.7l-2-2M7.3 7.3l-2-2',
};

type Props = {
  /** The portal's first screen: the brand links here, and it is current only on itself. */
  home: string;
  /** The portal's name under the brand. */
  brandSub: string;
  /** Where "My profile" goes. Left out by a portal with no account screen. */
  accountHref?: string;
  defaultCollapsed: boolean;
  groups: NavGroup[];
  user: ConsoleUser;
  signOut: () => Promise<void>;
  children: ReactNode;
};

/** The signed-in frame of a portal: side menu, header and the open screen. No inline `style` anywhere: the CSP forbids it. */
/** A small spinner on the menu entry that was clicked, until its screen arrives. */
function Opening() {
  const {pending} = useLinkStatus();
  return pending ? <span className={styles.opening} role="status" aria-label="Opening" /> : null;
}

export function ConsoleShell({home, brandSub, accountHref, defaultCollapsed, groups, user, signOut, children}: Props) {
  const pathname = usePathname();
  const [collapsed, setCollapsed] = useState(defaultCollapsed);
  const [drawer, setDrawer] = useState(false); // phones and small tablets
  const nav = useRef<HTMLElement>(null);
  const menuButton = useRef<HTMLButtonElement>(null);

  // A link is current on its own screen and the ones under it, except the home screen.
  const isActive = (href: string) => pathname === href || (href !== home && pathname.startsWith(`${href}/`));
  const section = groups.find(({items}) => items.some((item) => isActive(item.href)));
  const current = section?.items.find((item) => isActive(item.href));
  // Account settings is reached from the profile menu, so it has no side-menu entry to name it.
  const title = current?.label ?? (accountHref && pathname === accountHref ? 'Account settings' : '');

  function toggle() {
    const next = !collapsed;
    setCollapsed(next);
    // A cookie, so the server draws the right width and the menu never jumps on load.
    document.cookie = `console-menu=${next ? 'collapsed' : 'open'}; path=/; max-age=31536000; samesite=lax`;
  }

  // Bring the current page's link into view in a long menu.
  useEffect(() => {
    const list = nav.current;
    const link = list?.querySelector<HTMLElement>('[aria-current="page"]');
    if (!list || !link) return;
    const box = link.getBoundingClientRect();
    const area = list.getBoundingClientRect();
    if (box.top >= area.top && box.bottom <= area.bottom) return;
    list.scrollBy({top: box.top - area.top - (area.height - box.height) / 2});
  }, [pathname]);

  useEffect(() => {
    if (!drawer) return;
    const opener = menuButton.current;
    nav.current?.querySelector('a')?.focus();
    const wide = window.matchMedia('(min-width: 901px)');
    const onWide = () => setDrawer(false);
    const onKey = (event: KeyboardEvent) => event.key === 'Escape' && setDrawer(false);
    wide.addEventListener('change', onWide);
    document.addEventListener('keydown', onKey);
    return () => {
      wide.removeEventListener('change', onWide);
      document.removeEventListener('keydown', onKey);
      opener?.focus(); // back to the menu button after closing
    };
  }, [drawer]);

  return (
    <div className={styles.shell} data-collapsed={collapsed} data-drawer={drawer}>
      <aside className={styles.sidebar} id="console-menu">
        <Link href={home} className={styles.brand} aria-label="SO-CALLED SALON home">
          <span className={styles.mark} aria-hidden="true">S.</span>
          <span className={styles.fade}>
            <span className={styles.brandName}>SO-CALLED.</span>
            <span className={styles.brandSub}>{brandSub}</span>
          </span>
        </Link>
        <nav ref={nav} className={styles.nav} aria-label="Main">
          {groups.map(({label: group, items}) => (
            <div key={group} role="group" aria-label={group}>
              <p className={styles.section}><span className={styles.fade}>{group}</span></p>
              {items.map(({label, href, slug}) => (
                <Link key={href} href={href} className={styles.link} title={collapsed ? label : undefined}
                  aria-current={href === current?.href ? 'page' : undefined} onClick={() => setDrawer(false)}>
                  <svg aria-hidden="true" width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.9" strokeLinecap="round" strokeLinejoin="round">
                    <path d={ICONS[slug] ?? ICONS.tenants} />
                  </svg>
                  <span className={styles.fade}>{label}</span>
                  <Opening />
                </Link>
              ))}
            </div>
          ))}
        </nav>
        <button type="button" className={styles.handle} aria-label={collapsed ? 'Expand menu' : 'Collapse menu'} aria-expanded={!collapsed} aria-controls="console-menu" onClick={toggle}>
          <span>
            <svg aria-hidden="true" width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.6" strokeLinecap="round" strokeLinejoin="round">
              <path d="M15 6l-6 6 6 6" />
            </svg>
          </span>
        </button>
      </aside>
      <div className={styles.backdrop} onClick={() => setDrawer(false)} />

      <div className={styles.content} inert={drawer}>
        {/* The header lives here, so it stays on screen while pages change. */}
        <header className={styles.header}>
          <button ref={menuButton} type="button" className={styles.menuButton} aria-label="Open menu" aria-expanded={drawer} aria-controls="console-menu" onClick={() => setDrawer(true)}>
            <svg aria-hidden="true" width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round">
              <path d="M4 7h16M4 12h16M4 17h16" />
            </svg>
          </button>
          <p className={styles.crumbs}>
            {current && current.label !== section?.label && (
              <span className={styles.crumbSection}>{section?.label}<span aria-hidden="true"> / </span></span>
            )}
            <strong>{title}</strong>
          </p>
          <ProfileMenu user={user} signOut={signOut} accountHref={accountHref} />
        </header>
        {children}
      </div>
    </div>
  );
}
