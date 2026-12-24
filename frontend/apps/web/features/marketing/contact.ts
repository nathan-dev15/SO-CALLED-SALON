import 'server-only';

/** The support address the operator sets in SUPPORT_EMAIL. Anything that is not a plain address is ignored. */
export function supportEmail(): string | undefined {
  const value = process.env.SUPPORT_EMAIL?.trim();
  return value && /^[^\s@<>"',;:()\\]+@[^\s@<>"',;:()\\]+\.[^\s@<>"',;:()\\]+$/.test(value) ? value : undefined;
}
