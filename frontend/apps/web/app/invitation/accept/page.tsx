import Link from 'next/link';
import {NewPasswordForm} from '../../../components/new-password-form';

export const metadata = {title: 'Accept your invitation', robots: {index: false, follow: false}};
// Rendered per request, so that a per-request script nonce can be applied.
export const dynamic = 'force-dynamic';

export default function Page() {
  return (
    <main className="mx-auto max-w-md p-8">
      <Link className="tap" href="/">Home</Link>
      <h1 className="my-6 text-3xl font-bold">Accept your invitation</h1>
      <NewPasswordForm kind="invitation" />
    </main>
  );
}
