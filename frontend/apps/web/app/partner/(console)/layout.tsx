import {cookies} from 'next/headers';
import type {ReactNode} from 'react';
import {ConsoleShell} from '@salon/ui/console';
import {ownerNav} from '../../../features/partner/nav';
import {signOut} from '../../../lib/actions';
import {actsAs, cookieName, getSession} from '../../../lib/session';

/** The side menu and header of every signed-in owner screen. It draws nothing of its own for anyone else: each
    page under it still checks the session and permission itself. */
export default async function PartnerLayout({children}: {children: ReactNode}) {
  const jar = await cookies();
  const session = jar.get(cookieName)?.value ? await getSession() : null;
  if (!session || !actsAs(session.role, 'TENANT_ADMIN') || session.must_change_password) return children;
  const branch = session.role === 'BRANCH';
  const title = branch ? 'Branch' : 'Salon owner';
  const groups = ownerNav(session.permissions, branch);
  return (
    <ConsoleShell home={branch ? '/partner/branches' : '/partner/dashboard'} brandSub={title} defaultCollapsed={jar.get('console-menu')?.value === 'collapsed'}
      groups={groups} user={{name: session.display_name || title}} signOut={signOut}>
      {children}
    </ConsoleShell>
  );
}
