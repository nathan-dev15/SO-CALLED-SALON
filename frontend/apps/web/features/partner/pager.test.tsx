import {render, screen} from '@testing-library/react';
import {describe, expect, it, vi} from 'vitest';

vi.mock('next/link', () => ({default: ({children, href, ...rest}: {children: React.ReactNode; href: string; [k: string]: unknown}) => <a href={href} {...rest}>{children}</a>}));

import {Pager} from './pager';

describe('Pager', () => {
  it('renders page text and navigation on page 1', () => {
    render(<Pager page={1} hasNext nextHref="/partner/stylists?cursor=abc&page=2" />);
    const nav = screen.getByRole('navigation', {name: 'Pagination'});
    expect(nav).toBeInTheDocument();
    expect(screen.getByText('Page 1')).toBeInTheDocument();
    const prev = screen.getByText('Previous');
    expect(prev).toHaveAttribute('aria-disabled', 'true');
    const next = screen.getByRole('link', {name: 'Next'});
    expect(next).toHaveAttribute('href', '/partner/stylists?cursor=abc&page=2');
  });

  it('shows page 2 with active previous link', () => {
    render(<Pager page={2} hasNext nextHref="/partner/stylists?cursor=xyz&page=3" prevHref="/partner/stylists" />);
    expect(screen.getByText('Page 2')).toBeInTheDocument();
    const prev = screen.getByRole('link', {name: 'Previous'});
    expect(prev).toHaveAttribute('href', '/partner/stylists');
    const next = screen.getByRole('link', {name: 'Next'});
    expect(next).toHaveAttribute('href', '/partner/stylists?cursor=xyz&page=3');
  });

  it('disables Next on the last page', () => {
    render(<Pager page={3} hasNext={false} prevHref="/partner/stylists" />);
    expect(screen.getByText('Page 3')).toBeInTheDocument();
    const next = screen.getByText('Next');
    expect(next).toHaveAttribute('aria-disabled', 'true');
    expect(screen.getByRole('link', {name: 'Previous'})).toBeInTheDocument();
  });

  it('disables both buttons on a single page', () => {
    render(<Pager page={1} hasNext={false} />);
    expect(screen.getByText('Page 1')).toBeInTheDocument();
    expect(screen.getByText('Previous')).toHaveAttribute('aria-disabled', 'true');
    expect(screen.getByText('Next')).toHaveAttribute('aria-disabled', 'true');
  });

  it('applies disabled styling class to inactive buttons', () => {
    render(<Pager page={1} hasNext={false} />);
    const prev = screen.getByText('Previous');
    const next = screen.getByText('Next');
    expect(prev.className).toContain('disabled');
    expect(next.className).toContain('disabled');
  });
});
