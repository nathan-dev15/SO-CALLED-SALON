import type {MetadataRoute} from 'next';
import {siteUrl} from '../features/marketing/site';

/** Public pages may be indexed. Account, owner, stylist and booking screens may not. A trailing slash keeps /stylists/<id> open. */
const privatePaths = ['/partner/', '/stylist/', '/account', '/book/', '/login', '/register', '/verify-email', '/password/', '/invitation/'];

export default function robots(): MetadataRoute.Robots {
  const site = siteUrl();
  return {rules: {userAgent: '*', allow: '/', disallow: privatePaths}, ...(site ? {sitemap: `${site}/sitemap.xml`} : {})};
}
