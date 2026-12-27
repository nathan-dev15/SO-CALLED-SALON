import {cookies} from 'next/headers';
import type {ReactNode} from 'react';
import {ConsoleShell} from '@salon/ui/console';
import {readAccount} from '../../features/account/read';
import {navFor} from '../../features/management/nav';
import {signOut} from '../../lib/actions';
import {cookieName, getSession} from '../../lib/session';

/** The side menu and header of every signed-in screen. It draws nothing of its own for anyone else: each page
    under it still checks the session and permission itself. */
export default async function DashboardLayout({children}: {children: ReactNode}) {
  const jar = await cookies();
  const token = jar.get(cookieName)?.value;
  const session = token ? await getSession() : null;
  if (!token || !session || session.role !== 'SUPER_ADMIN' || !session.mfa_verified) return children;
  const account = await readAccount(token);
  const picture = account?.picture_upload_id;
  const user = {
    name: account?.name || session.display_name || 'Super admin',
    email: account?.email,
    // The id changes with the picture, so a new one is not hidden behind the cached old one.
    image: picture ? `/account-picture?v=${encodeURIComponent(picture)}` : undefined,
  };
  return (
    <ConsoleShell home="/dashboard" brandSub="Super admin" accountHref="/dashboard/account" defaultCollapsed={jar.get('console-menu')?.value === 'collapsed'} groups={navFor('SUPER_ADMIN', session.permissions)} user={user} signOut={signOut}>
      {children}
    </ConsoleShell>
  );
}
