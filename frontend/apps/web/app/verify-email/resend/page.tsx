import Link from 'next/link';
import {notFound} from 'next/navigation';
import {ResendVerificationForm} from '../../../components/resend-verification-form';
import {bookingEnabled} from '../../../features/marketplace/flags';
import {bookingTitle} from '../../../lib/titles';

// Next.js sends a page's metadata even when the page answers 404, so the name is given only while the page exists.
export const generateMetadata = () => ({...bookingTitle('Send a new verification email')(), robots: {index: false, follow: false}});
// Rendered per request, so that a per-request script nonce can be applied.
export const dynamic = 'force-dynamic';

export default function Page() {
  if (!bookingEnabled()) notFound();
  return (
    <main className="mx-auto max-w-md p-8">
      <Link className="tap" href="/">Home</Link>
      <h1 className="my-6 text-3xl font-bold">Send a new verification email</h1>
      <ResendVerificationForm />
    </main>
  );
}
