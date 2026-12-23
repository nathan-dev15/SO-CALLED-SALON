import Link from 'next/link';
import {NewPasswordForm} from '../../../components/new-password-form';
import {bookingEnabled} from '../../../features/marketplace/flags';

export const metadata = {title: 'Reset your password', robots: {index: false, follow: false}};
// Rendered per request, so that a per-request script nonce can be applied.
export const dynamic = 'force-dynamic';

export default function Page() {
  return (
    <main className="mx-auto max-w-md p-8">
      <Link className="tap" href="/">Home</Link>
      <h1 className="my-6 text-3xl font-bold">Reset your password</h1>
      <NewPasswordForm kind="reset" customerSignIn={bookingEnabled()} />
    </main>
  );
}
