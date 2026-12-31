import 'server-only';
import type {Metadata} from 'next';
import {bookingEnabled} from '../features/marketplace/flags';
import {moduleFor} from '../features/management/config';
import {actsAs, getSession} from './session';

// Next.js sends a page's metadata even when the page answers 404. These name a page only for a request that may
// open it, so a refused or hidden address keeps the default title. The session is read once per request.

export const screenTitle = (role: string, slug: string) => async (): Promise<Metadata> => {
  const screen = moduleFor(role, slug);
  const session = await getSession();
  return screen && session && actsAs(session.role, role) && session.permissions.includes(screen.permission) ? {title: screen.label} : {};
};

export const customerTitle = (title: string) => async (): Promise<Metadata> => ((await getSession())?.role === 'CUSTOMER' ? {title} : {});

/** For the pages that exist only while customer booking is on. */
export const bookingTitle = (title: string) => (): Metadata => (bookingEnabled() ? {title} : {});
