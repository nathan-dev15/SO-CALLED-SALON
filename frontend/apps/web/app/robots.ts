import type {MetadataRoute} from 'next';
import {siteUrl} from '../features/marketing/site';

// Built per request, not at build time, so that SITE_URL set when the server starts is used.
export const dynamic = 'force-dynamic';

/** Public pages may be indexed. Account, owner, stylist and booking screens may not. A trailing slash keeps /stylists/<id> open. */
const privatePaths = ['/partner/', '/stylist/', '/account', '/book/', '/login', '/register', '/verify-email', '/password/', '/invitation/'];

export default function robots(): MetadataRoute.Robots {
  const site = siteUrl();
  return {rules: {userAgent: '*', allow: '/', disallow: privatePaths}, ...(site ? {sitemap: `${site}/sitemap.xml`} : {})};
}
