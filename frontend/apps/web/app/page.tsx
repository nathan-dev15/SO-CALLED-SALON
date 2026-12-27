import Link from 'next/link';
import {Header, Footer, SearchForm} from '../features/marketplace/components';
import {bookingEnabled} from '../features/marketplace/flags';
import {categories} from '../features/marketplace/model';
import {getMarketplace} from '../features/marketplace/repository';
import {supportEmail} from '../features/marketing/contact';
import {pickSalons} from '../features/marketing/featured';
import {getHomeConfig} from '../features/marketing/home-config';
import {getTopCategories} from '../features/marketing/top-categories';
import {BusinessTypes, Cities, ClosingCta, HomeFaq, HomeHero, HowItWorks, OwnersBand, PromoBanner, SalonsStrip, SignInDoors, TrustRow} from '../features/marketing/home-sections';

// The home page is built from sections in features/marketing/home-sections.tsx. Variants: booking on or off.
export default async function Home() {
  const booking = bookingEnabled();
  // The strip is left out when salon data cannot be read, or is demo data: the rest of the page does not depend on it.
  const [data, config, businessTypes] = await Promise.all([getMarketplace(), getHomeConfig(), getTopCategories()]);
  const salons = data.error || data.demo ? [] : pickSalons(data.salons);
  return (
    <>
      {/* The colour in the address makes an already open tab load the new sheet after the accent changes. */}
      <link rel="stylesheet" href={`/home-theme.css?accent=${encodeURIComponent(config.theme.accent)}`} precedence="default" />
      <Header />
      <main className="home-themed overflow-x-clip" data-accent={config.theme.accent}>
        <HomeHero booking={booking} search={<SearchForm />} dark={config.theme.hero_style === 'dark'} />
        {config.promo_banner_url && <PromoBanner />}
        <BusinessTypes items={businessTypes} />
        <SalonsStrip salons={salons} />
        <HowItWorks booking={booking} />
        <SignInDoors booking={booking} />
        <Cities />
        <section className="mx-auto w-full max-w-[1200px] px-6 pb-20">
          <h2 className="mb-6 text-3xl font-bold">Explore services</h2>
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-5">
            {categories.map((c) => (
              <Link key={c} href={`/discover?category=${c}`} className="rounded-2xl border bg-white p-6 font-bold hover:bg-[#e9eccf]">{c} →</Link>
            ))}
          </div>
        </section>
        <OwnersBand snow={config.snow_enabled} />
        <TrustRow booking={booking} />
        <HomeFaq booking={booking} contact={supportEmail()} />
        <ClosingCta />
      </main>
      <Footer />
    </>
  );
}
