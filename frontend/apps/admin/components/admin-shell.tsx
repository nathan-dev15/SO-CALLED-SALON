'use client';
import Link from 'next/link';
import {usePathname} from 'next/navigation';
import {useEffect, useState, type ComponentType} from 'react';
import {
  AuditIcon,
  CalendarIcon,
  CategoryIcon,
  DashboardIcon,
  MenuIcon,
  PlanIcon,
  ReportIcon,
  SalonIcon,
  SettingsIcon,
  StylistIcon,
  UsersIcon,
  type IconProps,
} from '@salon/ui';

export type NavItem = {href: string; label: string; slug: string};
export type NavGroup = {label: string; items: NavItem[]};

/** Where the icons-only choice is kept; each screen draws its own shell, so it has to outlive one. */
const COLLAPSED_KEY = 'admin-menu-collapsed';

/** One icon per released slug. A slug with no icon falls back to the salon mark rather than crash. */
const icons: Record<string, ComponentType<IconProps>> = {
  dashboard: DashboardIcon,
  tenants: SalonIcon,
  categories: CategoryIcon,
  appointments: CalendarIcon,
  users: UsersIcon,
  stylists: StylistIcon,
  plans: PlanIcon,
  reports: ReportIcon,
  audit: AuditIcon,
  settings: SettingsIcon,
};

const initials = (name: string) => name.split(/\s+/).filter(Boolean).slice(0, 2).map((part) => part[0]!.toUpperCase()).join('');

/** A window with its side panel marked: the collapse control. */
const PanelIcon = () => (
  <svg className="h-5 w-5" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" aria-hidden="true">
    <rect x="4" y="5" width="16" height="14" rx="2" /><path d="M10 5v14" />
  </svg>
);

/**
 * The real Super Admin layout: a grouped, collapsible sidebar with icons and `aria-current` on the open screen,
 * a header carrying the signed-in identity and a sign-out, and `next/link` navigation (never a bare `<a>`, so a
 * click is a client transition, not a cold reload). Responsive: the sidebar is a column from `md` up and a
 * togglable drawer below it. No inline `style` anywhere — the CSP forbids it; all state is class changes.
 */
export function AdminShell({
  title,
  name,
  role,
  groups,
  signOut,
  children,
}: {
  title: string;
  name?: string;
  role?: string;
  groups: NavGroup[];
  signOut: () => Promise<void>;
  children: React.ReactNode;
}) {
  const pathname = usePathname();
  // Hidden again when there is no picture to show.
  const [picture, setPicture] = useState(true);
  const [open, setOpen] = useState(false);
  const [collapsed, setCollapsed] = useState(false);
  const [closed, setClosed] = useState<ReadonlySet<string>>(new Set());
  useEffect(() => setCollapsed(window.localStorage.getItem(COLLAPSED_KEY) === '1'), []);
  const toggleCollapsed = () => {
    window.localStorage.setItem(COLLAPSED_KEY, collapsed ? '0' : '1');
    setCollapsed(!collapsed);
  };
  const toggleGroup = (label: string) => setClosed((before) => {
    const next = new Set(before);
    if (!next.delete(label)) next.add(label);
    return next;
  });
  // A nav link is current on its own screen and the ones under it, except `/dashboard`, which everything is under.
  const isCurrent = (href: string) => pathname === href || (href !== '/dashboard' && pathname.startsWith(`${href}/`));
  // Full literal class strings so Tailwind's source scan generates every variant (no dynamic prefix building).
  // When collapsed below `md`, the drawer is not only clipped to max-h-0 but made `invisible`, which takes its
  // links out of the tab order so keyboard focus cannot land on off-screen links; `md:visible` keeps the
  // always-open desktop sidebar focusable.
  const navClass = open
    ? 'admin-collapse grid w-full content-start gap-4 overflow-y-auto max-md:max-h-[80vh] md:min-h-0 md:flex-1 max-md:visible md:visible'
    : 'admin-collapse grid w-full content-start gap-4 overflow-y-auto max-md:max-h-0 md:min-h-0 md:flex-1 max-md:invisible md:visible';

  return (
    <div className={collapsed ? 'admin-shell md:grid md:grid-cols-[76px_1fr]' : 'admin-shell md:grid md:grid-cols-[256px_1fr]'}>
      <aside className="admin-sidebar flex md:sticky md:top-0 md:h-screen flex-col gap-4 p-4 max-md:flex-row max-md:flex-wrap max-md:items-center max-md:justify-between">
        <div className="flex w-full items-center justify-between gap-3">
          <Link href="/dashboard" className="admin-brand flex items-center gap-3" aria-label="SO-CALLED SALON home">
            <span className="admin-brand-tile" aria-hidden="true">S.</span>
            <span className={collapsed ? 'md:sr-only' : undefined}>
              <span className="block text-lg leading-tight text-[color:var(--white)]">SO-CALLED.</span>
              <span className="block text-[10px] tracking-[0.2em] text-[color:var(--white)]">SALON</span>
            </span>
          </Link>
        </div>
        {role && <p className={collapsed ? 'md:sr-only' : 'admin-workspace max-md:hidden'}>{role} workspace</p>}
        <nav
          id="admin-nav"
          aria-label={`${title} navigation`}
          className={navClass}
        >
          {groups.map((group) => (
            <div key={group.label} className="grid gap-1">
              <button
                type="button"
                className={collapsed ? 'admin-nav-group md:sr-only' : 'admin-nav-group'}
                aria-expanded={!closed.has(group.label)}
                onClick={() => toggleGroup(group.label)}
              >
                <span className="admin-nav-group-label">{group.label}</span>
                {closed.has(group.label) && <span aria-hidden="true">+</span>}
              </button>
              {(collapsed || !closed.has(group.label)) && group.items.map((item) => {
                const Icon = icons[item.slug] ?? SalonIcon;
                return (
                  <Link
                    key={item.href}
                    href={item.href}
                    aria-current={isCurrent(item.href) ? 'page' : undefined}
                    className="admin-nav-link"
                    title={collapsed ? item.label : undefined}
                    onClick={() => setOpen(false)}
                  >
                    <Icon className="h-[18px] w-[18px]" />
                    <span className={collapsed ? 'md:sr-only' : undefined}>{item.label}</span>
                  </Link>
                );
              })}
            </div>
          ))}
        </nav>
      </aside>
      <div className="flex min-w-0 flex-col">
        <header className="flex items-center justify-between gap-3 border-b border-[color:var(--line)] px-6 py-4 max-md:px-4">
          <div className="flex items-center gap-3">
            {/* The wrappers do the hiding: a button class that sets `display` would win over a utility on the button. */}
            <span className="max-md:hidden">
              <button type="button" className="admin-menu-btn" aria-pressed={collapsed} onClick={toggleCollapsed}>
                <PanelIcon /><span className="ui-sr-only">{collapsed ? 'Expand menu' : 'Collapse menu'}</span>
              </button>
            </span>
            <span className="md:hidden">
              <button type="button" className="admin-menu-btn" aria-expanded={open} aria-controls="admin-nav" onClick={() => setOpen((v) => !v)}>
                <MenuIcon className="h-5 w-5" /><span className="ui-sr-only">Menu</span>
              </button>
            </span>
            <span className="ui-display font-bold leading-tight text-[color:var(--ink)]">
              <span className="block text-lg">SO-CALLED.</span>
              <span className="block text-[10px] tracking-[0.2em]">CONSOLE</span>
            </span>
          </div>
          <div className="flex items-center gap-3">
            <Link href="/dashboard/account" className="ui-avatar overflow-hidden" title="Account settings">
              {picture
                ? <img src="/account-picture" alt="" width={42} height={42} className="h-full w-full object-cover" onError={() => setPicture(false)} />
                : <span aria-hidden="true">{initials(name ?? title)}</span>}
              <span className="ui-sr-only">Account settings for {name ?? title}</span>
            </Link>
            <form action={signOut}>
              <button className="ui-btn ui-btn-outline">Sign out</button>
            </form>
          </div>
        </header>
        <main className="min-w-0 flex-1 p-6 max-md:p-4">{children}</main>
      </div>
    </div>
  );
}
