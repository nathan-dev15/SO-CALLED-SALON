import type {MetadataRoute} from 'next';
import {siteUrl} from '../features/marketing/site';
import {getMarketplace} from '../features/marketplace/repository';

// Built per request: the salon list changes as salons are approved.
export const dynamic = 'force-dynamic';

/** The public pages, plus one page per listed salon. Empty until SITE_URL is set, because a sitemap needs full addresses. */
export default async function sitemap(): Promise<MetadataRoute.Sitemap> {
  const site = siteUrl();
  if (!site) return [];
  const pages = ['/', '/discover', '/for-salons'].map((path) => ({url: `${site}${path === '/' ? '' : path}`}));
  const data = await getMarketplace();
  if (data.error || data.demo) return pages;
  return [...pages, ...data.salons.map((salon) => ({url: `${site}/salons/${encodeURIComponent(salon.id)}`}))];
}
