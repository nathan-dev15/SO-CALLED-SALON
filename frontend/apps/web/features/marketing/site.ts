import 'server-only';

/**
 * The public address of the web app, from SITE_URL, used in the sitemap and robots.txt.
 * Only an https address (or http on this machine) is accepted; anything else counts as not set.
 */
export function siteUrl(): string | undefined {
  const raw = process.env.SITE_URL?.trim();
  if (!raw) return undefined;
  try {
    const url = new URL(raw);
    const local = url.protocol === 'http:' && (url.hostname === 'localhost' || url.hostname === '127.0.0.1');
    return url.protocol === 'https:' || local ? url.origin : undefined;
  } catch {
    return undefined;
  }
}
