import {describe, expect, it} from 'vitest';
import {formatPrice} from './format';

describe('formatPrice', () => {
  it.each([
    [0, '₹0'],
    [500, '₹500'],
    [999, '₹999'],
    [1000, '₹1,000'],
    [1200, '₹1,200'],
    [12500, '₹12,500'],
    [100000, '₹1,00,000'],
    [1250000, '₹12,50,000'],
    [123456789, '₹12,34,56,789'],
  ])('groups the digits the Indian way: %d is %s', (amount, text) => {
    expect(formatPrice(amount)).toBe(text);
  });

  it.each([
    [499.5, '₹499.50'],
    [499.99, '₹499.99'],
    [1299.5, '₹1,299.50'],
    [0.5, '₹0.50'],
  ])('shows both paise digits when there are paise: %d is %s', (amount, text) => {
    expect(formatPrice(amount)).toBe(text);
  });

  it('leaves out ".00" for whole rupees, even when the number carries float noise', () => {
    expect(formatPrice(300.0)).toBe('₹300');
    expect(formatPrice(899.9999999999999)).toBe('₹900');
    expect(formatPrice(0.1 + 0.2)).toBe('₹0.30');
  });
});
