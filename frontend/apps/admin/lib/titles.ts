import 'server-only';
import type {Metadata} from 'next';
import {moduleFor} from '../features/management/config';
import {getSession} from './session';

/**
 * Next.js sends a page's metadata even when the page answers 404. A screen is therefore named only to a session
 * that may open it, so that for anyone else every address looks the same.
 */
export const screenTitle = (slug: string) => async (): Promise<Metadata> => {
  const screen = moduleFor('SUPER_ADMIN', slug);
  const session = await getSession();
  const allowed = screen && session?.role === 'SUPER_ADMIN' && session.mfa_verified && session.permissions.includes(screen.permission);
  return allowed ? {title: screen.label} : {};
};
