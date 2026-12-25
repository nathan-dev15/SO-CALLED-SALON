import {render, screen} from '@testing-library/react';
import {describe, expect, it} from 'vitest';
import {StatusBadge, type Tone} from './badge';

const tones: Tone[] = ['ok', 'warn', 'bad', 'muted', 'info'];

describe('StatusBadge', () => {
  it('writes the state out, whatever the tone', () => {
    render(<>{tones.map((tone) => <StatusBadge key={tone} tone={tone} label={`Tone ${tone}`} />)}</>);
    for (const tone of tones) expect(screen.getByText(`Tone ${tone}`)).toBeInTheDocument();
  });

  it('gives each tone its own class, so colour backs the words up', () => {
    const {container} = render(<>{tones.map((tone) => <StatusBadge key={tone} tone={tone} label={tone} />)}</>);
    const classes = [...container.querySelectorAll('.ui-pill')].map((pill) => pill.className);
    expect(new Set(classes).size).toBe(tones.length);
    expect(classes.every((name) => name.startsWith('ui-pill'))).toBe(true);
  });

  it('is muted unless a tone says otherwise, so an unknown state never reads as healthy', () => {
    const {container} = render(<StatusBadge label="Unknown" />);
    expect(container.querySelector('.ui-pill-muted')).toBeInTheDocument();
  });

  it('hides the dot from a screen reader, which has the label already', () => {
    const {container} = render(<StatusBadge tone="ok" dot label="Live" />);
    expect(container.querySelector('.ui-pill-dot')).toHaveAttribute('aria-hidden', 'true');
    expect(screen.getByText('Live')).toBeInTheDocument();
  });

  it('writes no inline style', () => {
    const {container} = render(<StatusBadge tone="bad" label="Cancelled" />);
    expect(container.querySelector('[style]')).toBeNull();
  });
});
