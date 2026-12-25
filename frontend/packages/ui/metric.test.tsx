import {render, screen} from '@testing-library/react';
import {describe, expect, it} from 'vitest';
import {money} from './format';
import {Metric} from './metric';

describe('Metric', () => {
  it('reads as a label and its number', () => {
    render(<Metric label="Revenue this month" value={money(48000)} />);
    expect(screen.getByText('Revenue this month')).toBeInTheDocument();
    expect(screen.getByText(/48,000/)).toBeInTheDocument();
  });

  it('turns the whole card into one link when it points somewhere', () => {
    render(<Metric label="Pending approvals" value={3} href="/dashboard/tenants" />);
    const link = screen.getByRole('link', {name: /Pending approvals/});
    expect(link).toHaveAttribute('href', '/dashboard/tenants');
    expect(link).toHaveClass('tap'); // responsive.css gives a standalone link its 44px on phones
  });

  it('adds no heading, so the page keeps exactly one h1', () => {
    const {container} = render(<Metric label="Bookings today" value={12} hint="Since midnight IST" />);
    expect(container.querySelectorAll('h1, h2, h3, h4, h5, h6')).toHaveLength(0);
    expect(screen.getByText('Since midnight IST')).toBeInTheDocument();
  });

  it('colours a good or bad number without that being the only clue', () => {
    const {container} = render(<Metric label="Cancellations" value="4" tone="bad" hint="4 of 52 bookings" />);
    expect(container.querySelector('.ui-metric-bad')).toHaveTextContent('4');
    expect(screen.getByText('4 of 52 bookings')).toBeInTheDocument();
  });

  it('writes no inline style', () => {
    const {container} = render(<Metric label="Revenue" value={money(1200)} href="/x" tone="ok" hint="up" />);
    expect(container.querySelector('[style]')).toBeNull();
  });
});
