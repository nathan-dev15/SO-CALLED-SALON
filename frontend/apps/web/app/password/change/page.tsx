import {redirect} from 'next/navigation';
import {ChangeTemporaryPassword} from '../../../features/account/change-temporary-password';
import {getSession} from '../../../lib/session';

export const metadata = {title: 'Set a new password', robots: {index: false, follow: false}};
export const dynamic = 'force-dynamic';

export default async function Page() {
  if (!(await getSession())) redirect('/partner/login');
  return (
    <main className="mx-auto max-w-md p-8">
      <h1 className="my-6 text-3xl font-bold">Set a new password</h1>
      <p className="mb-6">You signed in with a temporary password. Choose your own to continue.</p>
      <ChangeTemporaryPassword />
    </main>
  );
}
