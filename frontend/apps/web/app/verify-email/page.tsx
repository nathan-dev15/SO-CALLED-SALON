import Link from 'next/link';
import {notFound} from 'next/navigation';
import {VerifyEmailForm} from '../../components/verify-email-form';
import {bookingEnabled} from '../../features/marketplace/flags';

export const metadata = {title: 'Verify your email', robots: {index: false, follow: false}};
// Rendered per request, so that a per-request script nonce can be applied.
export const dynamic = 'force-dynamic';

export default function Page() {
  if (!bookingEnabled()) notFound();
  return (
    <main className="mx-auto max-w-md p-8">
      <Link className="tap" href="/">Home</Link>
      <h1 className="my-6 text-3xl font-bold">Verify your email</h1>
      <VerifyEmailForm />
    </main>
  );
}
