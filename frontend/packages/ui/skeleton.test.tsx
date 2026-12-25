import {render, screen} from '@testing-library/react';
import {describe, expect, it} from 'vitest';
import {Skeleton} from './skeleton';

describe('Skeleton', () => {
  it('tells a screen reader that something is loading', () => {
    render(<Skeleton rows={2} />);
    expect(screen.getByRole('status')).toHaveAttribute('aria-busy', 'true');
    expect(screen.getByText('Loading…')).toBeInTheDocument();
  });

  it('draws one bar per row, and an extra block for a card', () => {
    const {container} = render(<Skeleton rows={4} />);
    expect(container.querySelectorAll('.ui-skeleton')).toHaveLength(4);
    const card = render(<Skeleton rows={2} card />).container;
    expect(card.querySelectorAll('.ui-skeleton')).toHaveLength(3);
    expect(card.querySelector('.ui-card')).toBeInTheDocument();
  });

  it('hides the bars themselves, which say nothing out loud', () => {
    const {container} = render(<Skeleton rows={2} label="Loading appointments…" />);
    expect([...container.querySelectorAll('.ui-skeleton')].every((bar) => bar.getAttribute('aria-hidden') === 'true')).toBe(true);
    expect(screen.getByText('Loading appointments…')).toBeInTheDocument();
  });

  it('moves only for a reader who has not asked for less motion', () => {
    const {container} = render(<Skeleton rows={1} />);
    // `motion-safe:` is Tailwind for @media (prefers-reduced-motion: no-preference).
    expect(container.querySelector('.ui-skeleton')?.className).toContain('motion-safe:animate-[ui-shimmer');
    expect(container.querySelector('.ui-skeleton')?.className).not.toMatch(/(^|\s)animate-/);
  });

  it('writes no inline style', () => {
    const {container} = render(<Skeleton rows={3} card />);
    expect(container.querySelector('[style]')).toBeNull();
  });
});
