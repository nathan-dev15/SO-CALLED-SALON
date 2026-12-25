'use client';
import Link from 'next/link';
import {usePathname} from 'next/navigation';
import {useState, type ComponentType} from 'react';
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
  const [open, setOpen] = useState(false);
  // A nav link is current when the path is exactly its href (so `/dashboard` does not light up on every child).
  const isCurrent = (href: string) => pathname === href;
  // Full literal class strings so Tailwind's source scan generates every variant (no dynamic prefix building).
  // When collapsed below `md`, the drawer is not only clipped to max-h-0 but made `invisible`, which takes its
  // links out of the tab order so keyboard focus cannot land on off-screen links; `md:visible` keeps the
  // always-open desktop sidebar focusable.
  const navClass = open
    ? 'admin-collapse grid w-full gap-4 overflow-hidden max-md:max-h-[80vh] md:max-h-none max-md:visible md:visible'
    : 'admin-collapse grid w-full gap-4 overflow-hidden max-md:max-h-0 md:max-h-none max-md:invisible md:visible';

  return (
    <div className="admin-shell md:grid md:grid-cols-[256px_1fr]">
      <aside className="admin-sidebar flex flex-col gap-4 p-4 max-md:flex-row max-md:flex-wrap max-md:items-center max-md:justify-between">
        <div className="flex w-full items-center justify-between gap-3">
          <Link href="/dashboard" className="admin-brand text-lg">{title}</Link>
          <button
            type="button"
            className="ui-btn ui-btn-outline md:hidden"
            aria-expanded={open}
            aria-controls="admin-nav"
            onClick={() => setOpen((v) => !v)}
          >
            <MenuIcon /><span className="ui-sr-only">Menu</span>
          </button>
        </div>
        <nav
          id="admin-nav"
          aria-label={`${title} navigation`}
          className={navClass}
        >
          {groups.map((group) => (
            <div key={group.label} className="grid gap-1">
              <p className="admin-nav-group-label">{group.label}</p>
              {group.items.map((item) => {
                const Icon = icons[item.slug] ?? SalonIcon;
                return (
                  <Link
                    key={item.href}
                    href={item.href}
                    aria-current={isCurrent(item.href) ? 'page' : undefined}
                    className="admin-nav-link"
                    onClick={() => setOpen(false)}
                  >
                    <Icon className="h-[18px] w-[18px]" />
                    <span>{item.label}</span>
                  </Link>
                );
              })}
            </div>
          ))}
        </nav>
      </aside>
      <div className="flex min-w-0 flex-col">
        <header className="flex items-center justify-between gap-3 border-b border-[color:var(--line)] bg-[color:var(--white)] px-6 py-4 max-md:px-4">
          <div className="min-w-0">
            <p className="ui-display truncate font-bold text-[color:var(--ink)]">{name ?? title}</p>
            {role && <p className="ui-muted">{role}</p>}
          </div>
          <form action={signOut}>
            <button className="ui-btn ui-btn-outline">Sign out</button>
          </form>
        </header>
        <main className="min-w-0 flex-1 p-6 max-md:p-4">{children}</main>
      </div>
    </div>
  );
}
