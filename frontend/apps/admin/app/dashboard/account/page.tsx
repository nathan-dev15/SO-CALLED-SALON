import {cookies} from 'next/headers';
import {AccountSettings} from '../../../features/account/account';
import {readAccount} from '../../../features/account/read';
import {authorize} from '../../../features/management/repository';
import {cookieName} from '../../../lib/session';

export const metadata = {title: 'Account settings'};

export default async function Page() {
  await authorize('SUPER_ADMIN', 'dashboard');
  const account = await readAccount((await cookies()).get(cookieName)?.value ?? '');
  return (
    <main className="min-w-0 p-6 max-md:p-4">
      <h1 className="mb-5 ui-display text-3xl font-bold">Account settings</h1>
      {account ? <AccountSettings account={account} /> : <p role="alert">Your account could not be loaded. Try again.</p>}
    </main>
  );
}
