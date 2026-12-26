import {render, screen, within} from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import {describe, expect, it, vi} from 'vitest';
import {AdminShell, type NavGroup} from './admin-shell';

vi.mock('next/navigation', () => ({usePathname: () => '/dashboard/tenants'}));

const groups: NavGroup[] = [
  {label: 'Overview', items: [{href: '/dashboard', label: 'Overview', slug: 'dashboard'}]},
  {label: 'Salons', items: [{href: '/dashboard/tenants', label: 'Salons & tenants', slug: 'tenants'}, {href: '/dashboard/categories', label: 'Global categories', slug: 'categories'}]},
];

const renderShell = () => render(<AdminShell title="Administration" name="Ada Admin" role="Super admin" groups={groups} signOut={vi.fn(async () => {})}>content</AdminShell>);

describe('AdminShell', () => {
  it('draws the grouped sidebar with the signed-in identity and a sign out', () => {
    renderShell();
    expect(screen.getByText('Overview', {selector: '.admin-nav-group-label'})).toBeInTheDocument();
    expect(screen.getByText('Salons', {selector: '.admin-nav-group-label'})).toBeInTheDocument();
    expect(screen.getByRole('link', {name: 'Account settings for Ada Admin'})).toHaveAttribute('href', '/dashboard/account');
    expect(screen.getByRole('button', {name: 'Sign out'})).toBeInTheDocument();
  });

  it('navigates with links (never a reload) and marks the open screen with aria-current', () => {
    const {container} = renderShell();
    const salons = screen.getByRole('link', {name: /Salons & tenants/});
    expect(salons).toHaveAttribute('href', '/dashboard/tenants');
    expect(salons).toHaveAttribute('aria-current', 'page');
    expect(screen.getByRole('link', {name: /Global categories/})).not.toHaveAttribute('aria-current');
    // Every nav item is a real link element (next/link renders an anchor), the task's "never a bare <a>" rule.
    const nav = within(screen.getByRole('navigation', {name: /Administration/}));
    expect(nav.getAllByRole('link').length).toBe(3);
    expect(container.querySelector('[style]')).toBeNull();
  });

  it('takes the collapsed mobile drawer out of the tab order below md, and restores it when opened', async () => {
    renderShell();
    const nav = screen.getByRole('navigation', {name: /Administration/});
    const toggle = screen.getByRole('button', {name: /Menu/});
    // Collapsed: invisible below md (visibility:hidden removes links from the tab order), visible on desktop.
    expect(toggle).toHaveAttribute('aria-expanded', 'false');
    expect(nav.className).toContain('max-md:invisible');
    expect(nav.className).toContain('md:visible');
    await userEvent.click(toggle);
    expect(toggle).toHaveAttribute('aria-expanded', 'true');
    expect(nav.className).not.toContain('max-md:invisible');
    expect(nav.className).toContain('max-md:visible');
  });
});

describe('side menu', () => {
  it('folds one group and opens it again', async () => {
    renderShell();
    const heading = screen.getByRole('button', {name: 'Salons'});
    expect(heading).toHaveAttribute('aria-expanded', 'true');
    await userEvent.click(heading);
    expect(heading).toHaveAttribute('aria-expanded', 'false');
    expect(screen.queryByRole('link', {name: /Global categories/})).not.toBeInTheDocument();
    await userEvent.click(heading);
    expect(screen.getByRole('link', {name: /Global categories/})).toBeInTheDocument();
  });

  it('shrinks to icons, keeps every link named, shows folded groups and remembers the choice', async () => {
    window.localStorage.clear();
    const first = renderShell();
    await userEvent.click(screen.getByRole('button', {name: 'Salons'}));
    await userEvent.click(screen.getByRole('button', {name: 'Collapse menu'}));
    expect(screen.getByRole('link', {name: /Global categories/})).toBeInTheDocument();
    expect(screen.getByRole('button', {name: 'Expand menu'})).toBeInTheDocument();
    first.unmount();
    renderShell();
    expect(screen.getByRole('button', {name: 'Expand menu'})).toBeInTheDocument();
    window.localStorage.clear();
  });
});
