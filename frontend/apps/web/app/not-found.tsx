import type {Metadata} from 'next';
import Link from 'next/link';
import {Header, Footer} from '../features/marketplace/components';

export const metadata: Metadata = {title: {absolute: 'Page not found | SO-CALLED SALON'}};

export default function NotFound() {
  return (
    <>
      <Header />
      <main className="mx-auto max-w-4xl px-6">
        <h1 className="my-6 text-4xl font-bold">Page not found</h1>
        <p className="mb-6">This page does not exist, or the salon or stylist is not listed.</p>
        <Link href="/discover" className="inline-block rounded-full bg-[#20231f] px-6 py-3 text-white">Discover salons</Link>
      </main>
      <Footer />
    </>
  );
}
