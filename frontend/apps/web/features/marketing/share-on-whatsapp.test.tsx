import {render, screen} from '@testing-library/react';
import {describe, expect, it} from 'vitest';
import {ShareOnWhatsApp} from './share-on-whatsapp';

const textOf = (href: string) => {
  const url = new URL(href);
  expect(`${url.origin}${url.pathname}`).toBe('https://wa.me/');
  return url.searchParams.get('text');
};

describe('ShareOnWhatsApp', () => {
  it('opens WhatsApp with the salon and its address when the site address is known', () => {
    render(<ShareOnWhatsApp name="Lime Studio" place="Adyar, Chennai" path="/salons/lime-1" site="https://salons.example.com" />);
    const link = screen.getByRole('link', {name: /Share on WhatsApp/});
    expect(textOf(link.getAttribute('href') ?? '')).toBe('Lime Studio, Adyar, Chennai on SO-CALLED SALON: https://salons.example.com/salons/lime-1');
    expect(link).toHaveAttribute('target', '_blank');
    expect(link).toHaveAttribute('rel', 'noopener noreferrer');
  });

  it('tells screen reader users that it opens in a new tab', () => {
    render(<ShareOnWhatsApp name="Lime Studio" path="/salons/lime-1" site="https://salons.example.com" />);
    expect(screen.getByRole('link', {name: 'Share on WhatsApp (opens in a new tab)'})).toBeInTheDocument();
  });

  it('reads the address of the page in the browser when no site address is set', () => {
    render(<ShareOnWhatsApp name="Lime Studio" place="Adyar, Chennai" path="/salons/lime-1" />);
    const text = textOf(screen.getByRole('link', {name: /Share on WhatsApp/}).getAttribute('href') ?? '');
    expect(text).toBe(`Lime Studio, Adyar, Chennai on SO-CALLED SALON: ${window.location.origin}/salons/lime-1`);
  });

  it('keeps names with symbols intact in the message', () => {
    render(<ShareOnWhatsApp name="Ravi & Sons: Cuts #1" path="/salons/a-1" site="https://salons.example.com" />);
    const href = screen.getByRole('link', {name: /Share on WhatsApp/}).getAttribute('href') ?? '';
    expect(href).not.toContain('&Sons');
    expect(textOf(href)).toContain('Ravi & Sons: Cuts #1');
  });

  it('uses no inline style attribute, which the Content-Security-Policy forbids', () => {
    const {container} = render(<ShareOnWhatsApp name="A" path="/salons/a" site="https://salons.example.com" />);
    expect(container.querySelector('[style]')).toBeNull();
  });
});
