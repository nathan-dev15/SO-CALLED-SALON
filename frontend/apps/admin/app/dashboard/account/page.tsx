import {cookies} from 'next/headers';
import {z} from 'zod';
import {AdminShell} from '../../../components/admin-shell';
import {AccountSettings} from '../../../features/account/account';
import {navFor} from '../../../features/management/nav';
import {authorize} from '../../../features/management/repository';
import {signOut} from '../../../lib/actions';
import {backend} from '../../../lib/backend';
import {cookieName} from '../../../lib/session';

export const metadata = {title: 'Account settings'};

const details = z.object({email: z.string(), name: z.string(), phone: z.string(), picture_upload_id: z.string().nullable()});

async function read() {
  try {
    const token = (await cookies()).get(cookieName)?.value;
    const response = await backend('SUPER_ADMIN_ACCOUNT_PATH', {headers: {Authorization: `Bearer ${token}`}});
    return response.ok ? details.parse(await response.json()) : null;
  } catch {
    return null;
  }
}

export default async function Page() {
  const {session} = await authorize('SUPER_ADMIN', 'dashboard');
  const account = await read();
  return (
    <AdminShell title="Administration" name={session.display_name} role="Super admin" groups={navFor('SUPER_ADMIN', session.permissions)} signOut={signOut}>
      <h1 className="mb-5 ui-display text-3xl font-bold">Account settings</h1>
      {account ? <AccountSettings account={account} /> : <p role="alert">Your account could not be loaded. Try again.</p>}
    </AdminShell>
  );
}
