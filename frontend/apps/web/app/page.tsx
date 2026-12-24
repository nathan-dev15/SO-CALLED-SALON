import Link from 'next/link';
import {Header, Footer, SearchForm} from '../features/marketplace/components';
import {bookingEnabled} from '../features/marketplace/flags';
import {categories} from '../features/marketplace/model';
import {supportEmail} from '../features/marketing/contact';
import {Cities, ClosingCta, HomeFaq, HomeHero, HowItWorks, OwnersBand, TrustRow} from '../features/marketing/home-sections';

// The home page is built from sections in features/marketing/home-sections.tsx. Variants: booking on or off.
export default function Home() {
  const booking = bookingEnabled();
  return (
    <>
      <Header />
      <main className="overflow-x-clip">
        <HomeHero booking={booking} search={<SearchForm />} />
        <HowItWorks booking={booking} />
        <Cities />
        <section className="mx-auto w-full max-w-[1200px] px-6 pb-20">
          <h2 className="mb-6 text-3xl font-bold">Explore services</h2>
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-5">
            {categories.map((c) => (
              <Link key={c} href={`/discover?category=${c}`} className="rounded-2xl border bg-white p-6 font-bold hover:bg-[#e9eccf]">{c} →</Link>
            ))}
          </div>
        </section>
        <OwnersBand />
        <TrustRow booking={booking} />
        <HomeFaq booking={booking} contact={supportEmail()} />
        <ClosingCta />
      </main>
      <Footer />
    </>
  );
}
