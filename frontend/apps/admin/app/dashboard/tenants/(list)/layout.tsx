import type {ReactNode} from 'react';
import {authorize} from '../../../../features/management/repository';

/** Refuses before the loading skeleton starts streaming, so a visitor without access gets a real 404. */
export default async function Layout({children}: {children: ReactNode}) {
  await authorize('SUPER_ADMIN', 'tenants');
  return children;
}
