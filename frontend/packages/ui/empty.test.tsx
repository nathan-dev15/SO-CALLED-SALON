import {render, screen} from '@testing-library/react';
import {describe, expect, it} from 'vitest';
import {EmptyState} from './empty';

describe('EmptyState', () => {
  it('shows the title and the explanation', () => {
    render(<EmptyState title="No bookings yet" body="Appointments appear here as customers book them." />);
    expect(screen.getByText('No bookings yet')).toBeInTheDocument();
    expect(screen.getByText('Appointments appear here as customers book them.')).toBeInTheDocument();
  });

  it('adds no heading, so the page keeps exactly one h1', () => {
    const {container} = render(<EmptyState title="No bookings yet" />);
    expect(container.querySelectorAll('h1, h2, h3, h4, h5, h6')).toHaveLength(0);
    expect(screen.getByText('No bookings yet').tagName).toBe('P');
  });

  it('shows the way out when it is given one', () => {
    render(<EmptyState title="No services yet" action={<a href="/partner/services" className="ui-btn ui-btn-primary">Add a service</a>} />);
    expect(screen.getByRole('link', {name: 'Add a service'})).toHaveAttribute('href', '/partner/services');
  });

  it('writes no inline style', () => {
    const {container} = render(<EmptyState title="No bookings yet" body="Nothing here." />);
    expect(container.querySelector('[style]')).toBeNull();
  });
});
