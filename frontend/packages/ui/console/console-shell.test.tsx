import {render, screen, within} from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import {beforeEach, describe, expect, it, vi} from 'vitest';
import {ConsoleShell} from './console-shell';

const path = vi.hoisted(() => ({value: '/dashboard'}));
vi.mock('next/navigation', () => ({usePathname: () => path.value}));
// jsdom has no native popover: the menu is always drawn here.
vi.mock('../popover', () => ({
  Popover: ({children, trigger, label}: {children: (close: () => void) => React.ReactNode; trigger: React.ReactNode; label: string}) => (
    <><button type="button" aria-label={label}>{trigger}</button>{children(() => {})}</>
  ),
}));

const groups = [
  {label: 'Overview', items: [{href: '/dashboard', label: 'Overview', slug: 'dashboard'}]},
  {label: 'Marketplace', items: [{href: '/dashboard/tenants', label: 'Manage tenants', slug: 'tenants'}]},
  {label: 'Insights', items: [{href: '/dashboard/audit', label: 'Audit logs', slug: 'audit'}]},
];
const signOut = vi.fn(async () => {});
const shell = (defaultCollapsed = false) =>
  render(<ConsoleShell home="/dashboard" brandSub="Super admin" accountHref="/dashboard/account" defaultCollapsed={defaultCollapsed} groups={groups} user={{name: 'Ada Admin', email: 'ada@example.test'}} signOut={signOut}><p>Screen</p></ConsoleShell>);
const current = () => screen.getByRole('navigation', {name: 'Main'}).querySelector('[aria-current="page"]');

beforeEach(() => {
  path.value = '/dashboard';
  document.cookie = 'console-menu=; max-age=0; path=/';
});

describe('ConsoleShell', () => {
  it('lists every menu item under its group, with no inline style', () => {
    const {container} = shell();
    const insights = within(screen.getByRole('group', {name: 'Insights'}));
    expect(insights.getByRole('link', {name: 'Audit logs'})).toHaveAttribute('href', '/dashboard/audit');
    expect(container.querySelector('[style]')).toBeNull();
  });

  it('marks the open screen, and `/dashboard` only on itself', () => {
    path.value = '/dashboard/tenants/new';
    shell();
    expect(current()).toHaveTextContent('Manage tenants');
    expect(screen.getByRole('banner')).toHaveTextContent('Marketplace / Manage tenants');
  });

  it('remembers a collapsed menu in a cookie for the server to read', async () => {
    shell();
    await userEvent.click(screen.getByRole('button', {name: 'Collapse menu'}));
    expect(document.cookie).toContain('console-menu=collapsed');
    expect(screen.getByRole('button', {name: 'Expand menu'})).toHaveAttribute('aria-expanded', 'false');
  });

  it('shows who is signed in, with their profile and sign out', () => {
    shell();
    expect(screen.getByText('ada@example.test')).toBeInTheDocument();
    expect(screen.getByRole('link', {name: 'My profile'})).toHaveAttribute('href', '/dashboard/account');
    expect(screen.getByRole('button', {name: 'Sign out'}).closest('form')).not.toBeNull();
  });

  it('signs out once however often it is clicked', async () => {
    signOut.mockImplementation(() => new Promise<never>(() => {}));
    shell();
    const button = screen.getByRole('button', {name: 'Sign out'});
    for (let i = 0; i < 3; i++) await userEvent.click(button);
    expect(button).toBeDisabled();
    expect(button).toHaveTextContent('Signing out…');
    expect(signOut).toHaveBeenCalledTimes(1);
  });

  it('can be another portal: its own home, name and no profile link', () => {
    path.value = '/partner/services';
    const items = [{href: '/partner/dashboard', label: 'Overview', slug: 'dashboard'}, {href: '/partner/services', label: 'Services', slug: 'services'}];
    render(<ConsoleShell home="/partner/dashboard" brandSub="Salon owner" defaultCollapsed={false} groups={[{label: 'Salon', items}]} user={{name: 'Asha'}} signOut={signOut}><p>Screen</p></ConsoleShell>);
    expect(screen.getByRole('link', {name: 'SO-CALLED SALON home'})).toHaveAttribute('href', '/partner/dashboard');
    expect(screen.getByText('Salon owner')).toBeInTheDocument();
    expect(screen.queryByRole('link', {name: 'My profile'})).not.toBeInTheDocument();
    expect(current()).toHaveTextContent('Services');
  });

  it('names the account screen in the header', () => {
    path.value = '/dashboard/account';
    shell();
    expect(screen.getByText('Account settings')).toBeInTheDocument();
    expect(current()).toBeNull();
  });
});
