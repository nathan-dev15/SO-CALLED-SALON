/**
 * How the public pages and the booking flow show money. Prices are in rupees only (BR-7). The digits are grouped
 * the Indian way (12,50,000) and written by hand, not with Intl, so that the server and the browser always agree
 * and a hydrated page cannot mismatch.
 */
export function formatPrice(amount: number): string {
  // Whole rupees carry no decimals; anything else shows both paise digits ("499.50", not "499.5").
  const rounded = Math.round(amount * 100) / 100;
  const [whole = '0', paise] = (Number.isInteger(rounded) ? String(rounded) : rounded.toFixed(2)).split('.');
  const head = whole.slice(0, -3);
  const grouped = head ? `${head.replace(/\B(?=(\d{2})+(?!\d))/g, ',')},${whole.slice(-3)}` : whole;
  return `₹${grouped}${paise ? `.${paise}` : ''}`;
}
