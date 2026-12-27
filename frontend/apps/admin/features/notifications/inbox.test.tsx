import {render, screen} from '@testing-library/react';
import {describe, expect, it, vi} from 'vitest';
import {InboxView} from './inbox';

vi.mock('./actions', () => ({markRead: vi.fn()}));
vi.mock('next/navigation', () => ({useRouter: () => ({push: vi.fn()})}));

const item = (id: string, read: boolean) => ({id, values: {category: 'salons' as const, title: 'Salon waiting for approval', body: `Lime ${id}`, href: '/dashboard/tenants', at: '2026-12-20T10:00:00+00:00', read}});
const data = {rows: [item('a', false), item('b', true)], total: 2, all_total: 2, unread: 1};
const query = {state: '' as const, category: '' as const, page: 1, per: 10};

describe('notification inbox', () => {
  it('counts the unread ones and offers to mark only those', () => {
    render(<InboxView data={data} query={query} canWrite />);
    expect(screen.getByText('1 unread · 2 total')).toBeInTheDocument();
    expect(screen.getByRole('link', {name: 'Unread (1)'})).toHaveAttribute('href', '/dashboard/notifications?state=unread');
    expect(screen.getAllByRole('button', {name: /^Mark as read/})).toHaveLength(1);
    expect(screen.getByRole('button', {name: 'Mark all as read'})).toBeEnabled();
    expect(screen.getAllByRole('link', {name: 'View details'})).toHaveLength(2);
  });

  it('has no buttons without the write permission', () => {
    render(<InboxView data={data} query={query} canWrite={false} />);
    expect(screen.queryByRole('button', {name: /Mark/})).not.toBeInTheDocument();
  });

  it('numbers the pages and keeps the filter and page size in their links', () => {
    render(<InboxView data={{...data, total: 45}} query={{...query, state: 'unread', per: 20}} canWrite />);
    expect(screen.getByRole('link', {name: 'Page 2'})).toHaveAttribute('href', '/dashboard/notifications?state=unread&per=20&page=2');
  });

  it('says so when nothing is unread', () => {
    render(<InboxView data={{rows: [], total: 0, all_total: 2, unread: 0}} query={{...query, state: 'unread'}} canWrite />);
    expect(screen.getByRole('heading', {name: 'You’re all caught up'})).toBeInTheDocument();
    expect(screen.getByRole('button', {name: 'Mark all as read'})).toBeDisabled();
  });
});
