import Link from 'next/link';
import type {ReactNode} from 'react';
import {formatPrice} from '../../lib/format';
import {formatLocation, type Salon} from '../marketplace/model';
import {Snow} from './snow';

/**
 * The sections of the home page. Styling uses Tailwind classes and the few `home-*` rules in app/globals.css:
 * the Content-Security-Policy forbids inline styles, so nothing here may use a `style` attribute.
 * Only what the product does today is claimed; the plan is docs/sprints/sprint-08/MARKETING_SITE_PLAN.md.
 */

export const wrap = 'mx-auto w-full max-w-[1200px] px-6';
export const eyebrow = 'text-sm font-semibold tracking-[0.18em]';
export const sectionTitle = 'text-[clamp(30px,4vw,44px)] font-bold leading-[1.08] tracking-tight';

export function Check({tone = 'text-(--home-accent-on-dark)'}: {tone?: string}) {
  return (
    <svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.4" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true" className={`mt-0.5 flex-none ${tone}`}>
      <path d="M5 12.5l4.5 4.5L19 7.5" />
    </svg>
  );
}

function StepIcon({children}: {children: ReactNode}) {
  return (
    <svg width="40" height="40" viewBox="0 0 24 24" fill="none" stroke="#20231f" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      {children}
    </svg>
  );
}

/** Three cards in depth: choose a time, the two-minute hold, the confirmation. Decorative, so one label for all. */
function BookingScene({dark}: {dark: boolean}) {
  // The middle card is near-black; on the dark hero it needs its own shade and edge to be seen.
  const middle = dark ? 'border border-white/25 bg-[#3a3f37]' : 'bg-[#20231f]';
  return (
    <div role="img" aria-label="Illustration: choose a time, we hold it for you, then you get a confirmation" className="relative aspect-[1/1.05] w-full max-w-[480px] text-[#20231f] perspective-[1400px] max-[470px]:aspect-[1/1.6]">
      <div aria-hidden="true" className="home-floor absolute bottom-[3%] left-[12%] right-[2%] h-[9%] rounded-[50%]" />
      <div className="home-drift absolute inset-0 transform-3d rotate-x-[8deg] rotate-y-[-18deg]">
        <div className="absolute left-[26%] top-[1%] w-[70%] translate-z-[-80px] rounded-[22px] border border-black/10 bg-[#e9eccf] p-5 shadow-[0_30px_50px_-24px_rgba(32,35,31,0.4)]">
          <p className="text-xs font-semibold tracking-[0.14em] text-[#4b4e46]">1 · CHOOSE A TIME</p>
          <p className="mt-1.5 text-2xl font-bold">Mon 28 Dec</p>
          <div className="mt-3.5 flex flex-wrap gap-2">
            <span className="rounded-full bg-white px-3 py-2 text-sm font-medium">10:00 AM</span>
            <span className="rounded-full bg-[#20231f] px-3 py-2 text-sm font-semibold text-(--home-accent-on-dark)">10:30 AM</span>
            <span className="rounded-full bg-white px-3 py-2 text-sm font-medium max-[470px]:hidden">11:00 AM</span>
          </div>
        </div>
        <div data-card="hold" className={`absolute left-[6%] top-[31%] w-[70%] rounded-[22px] ${middle} p-5 text-[#faf9f2] shadow-[0_30px_50px_-24px_rgba(32,35,31,0.55)]`}>
          <p className="text-xs font-semibold tracking-[0.14em] text-(--home-accent-on-dark)">2 · WE HOLD IT FOR YOU</p>
          <p className="mt-2.5 text-5xl font-bold leading-none text-(--home-accent-on-dark)">01:58</p>
          <p className="mt-2 text-sm text-[#c9cbbf]">Confirm before the timer ends.</p>
        </div>
        <div className="absolute left-[24%] top-[62%] w-[72%] translate-z-[90px] rounded-[22px] border border-black/10 bg-white p-5 shadow-[0_36px_56px_-24px_rgba(32,35,31,0.5)]">
          <div className="flex items-center gap-3">
            <span className="flex size-10 flex-none items-center justify-center rounded-full bg-(--home-accent) text-(--home-on-accent)">
              <svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
                <path d="M5 12.5l4.5 4.5L19 7.5" />
              </svg>
            </span>
            <p className="text-xs font-semibold tracking-[0.14em] text-[#63752b]">3 · CONFIRMED</p>
          </div>
          <p className="mt-3 text-xl font-bold leading-tight">Mon 28 Dec 2026, 10:30 AM IST</p>
          <p className="mt-1.5 text-sm text-[#4b4e46]">A confirmation email is on its way.</p>
        </div>
      </div>
    </div>
  );
}

/** The owner portal in depth: a week calendar behind, today's list in front. */
export function PortalScene() {
  const bar = (top: string, height: string, tone: string) => <span className={`absolute inset-x-[10%] rounded-md ${top} ${height} ${tone}`} />;
  return (
    <div role="img" aria-label="Illustration of the owner portal: today's appointments in front of a weekly calendar" className="relative aspect-[1/0.9] w-full max-w-[500px] perspective-[1400px]">
      <div className="home-drift absolute inset-0 transform-3d rotate-x-[8deg] rotate-y-[-18deg]">
        <div className="absolute left-[16%] top-[4%] h-[62%] w-[80%] translate-z-[-60px] rounded-[22px] border border-white/15 bg-[#2e322c] p-[18px] shadow-[0_30px_50px_-24px_rgba(0,0,0,0.6)]">
          <p className="text-xs font-semibold tracking-[0.14em] text-[#c9cbbf]">THIS WEEK</p>
          <div className="mt-3.5 grid h-[68%] grid-cols-5 gap-2">
            <div className="relative rounded-[10px] bg-[#3a3f37]">{bar('top-[14%]', 'h-[26%]', 'bg-(--home-accent-on-dark)')}</div>
            <div className="relative rounded-[10px] bg-[#3a3f37]">{bar('top-[40%]', 'h-[30%]', 'bg-[#e9eccf]')}</div>
            <div className="relative rounded-[10px] bg-[#3a3f37]">{bar('top-[8%]', 'h-[22%]', 'bg-[#e9eccf]')}{bar('top-[56%]', 'h-[26%]', 'bg-(--home-accent-on-dark)')}</div>
            <div className="relative rounded-[10px] bg-[#3a3f37]">{bar('top-[30%]', 'h-[34%]', 'bg-(--home-accent-on-dark)')}</div>
            <div className="relative rounded-[10px] bg-[#3a3f37]">{bar('top-[18%]', 'h-[24%]', 'bg-[#e9eccf]')}</div>
          </div>
        </div>
        <div className="absolute left-[2%] top-[36%] w-[78%] translate-z-[60px] rounded-[22px] bg-[#faf9f2] p-5 text-[#20231f] shadow-[0_36px_56px_-24px_rgba(0,0,0,0.7)]">
          <p className="text-xs font-semibold tracking-[0.14em] text-[#63752b]">TODAY</p>
          <div className="flex justify-between gap-3 border-b border-black/10 py-2.5 text-[15px]"><span className="font-semibold">10:00 AM</span><span>Haircut</span></div>
          <div className="flex justify-between gap-3 border-b border-black/10 py-2.5 text-[15px]"><span className="font-semibold">11:30 AM</span><span>Hair colour</span></div>
          <div className="flex justify-between gap-3 pt-2.5 text-[15px]"><span className="font-semibold">2:00 PM</span><span>Beard trim</span></div>
        </div>
      </div>
    </div>
  );
}

export function HomeHero({booking, search, dark = false}: {booking: boolean; search: ReactNode; dark?: boolean}) {
  return (
    <div className={dark ? 'bg-[#20231f] text-[#faf9f2]' : undefined}>
    <section className={`${wrap} flex flex-wrap items-center gap-12 pb-16 pt-6`}>
      <div className="flex min-w-0 flex-[1_1_440px] flex-col gap-6">
        <p className={`${eyebrow} ${dark ? 'text-(--home-accent-on-dark)' : 'text-[#63752b]'}`}>BEAUTY. STYLE. SIMPLIFIED.</p>
        <h1 className="text-[clamp(40px,6vw,68px)] font-bold leading-[1.02] tracking-tight">
          Find your salon.
          {booking && <><br />Book your time.</>}
        </h1>
        <p className={`max-w-[520px] text-[19px] leading-relaxed ${dark ? 'text-[#c9cbbf]' : 'text-[#4b4e46]'}`}>
          Salons in Chennai, Coimbatore and Trichy: compare services and prices in rupees{booking ? ', and pick a time that suits you' : ''}.
        </p>
        <div className="max-w-[640px]">{search}</div>
        <a href="#owners" className="tap w-fit font-semibold">I run a salon →</a>
      </div>
      {booking && (
        <div className="flex min-w-0 flex-[1_1_420px] justify-center">
          <BookingScene dark={dark} />
        </div>
      )}
    </section>
    </div>
  );
}

/** The Super Admin's promo image, served by app/home-banner. */
export function BusinessTypes({items}: {items: {id: string; name: string}[]}) {
  if (!items.length) return null;
  return (
    <section className={`${wrap} py-10`} aria-labelledby="business-types">
      <h2 id="business-types" className="mb-6 text-3xl font-bold">Browse by business type</h2>
      <ul className="grid grid-cols-2 gap-4 sm:grid-cols-3 lg:grid-cols-5">
        {items.map((c) => (
          <li key={c.id} className="overflow-hidden rounded-2xl border bg-white">
            {/* eslint-disable-next-line @next/next/no-img-element */}
            <img src={`/category-image/${c.id}`} alt="" className="aspect-[4/3] w-full object-cover" />
            <p className="p-4 font-bold">{c.name}</p>
          </li>
        ))}
      </ul>
    </section>
  );
}

export function PromoBanner() {
  return (
    <section className={`${wrap} py-6`}>
      {/* eslint-disable-next-line @next/next/no-img-element */}
      <img src="/home-banner" alt="Promotion" className="max-h-[360px] w-full rounded-3xl object-cover" />
    </section>
  );
}

const tiles = ['bg-[#20231f] text-(--home-accent-on-dark)', 'bg-(--home-accent) text-(--home-on-accent)', 'bg-[#e9eccf] text-[#20231f]'];

/** A few of the listed salons. The public list has no approval date, so this does not claim they are new. */
export function SalonsStrip({salons}: {salons: Salon[]}) {
  if (!salons.length) return null;
  return (
    <section id="salons" className={`${wrap} flex flex-col gap-10 py-16`}>
      <div className="flex max-w-[640px] flex-col gap-3">
        <p className={`${eyebrow} text-[#63752b]`}>LISTED NOW</p>
        <h2 className={sectionTitle}>Salons you can find today</h2>
      </div>
      <ul className="m-0 grid list-none gap-8 p-0 perspective-[1200px] sm:grid-cols-2 lg:grid-cols-3">
        {salons.map((salon, i) => (
          <li key={salon.id} className="flex">
            <Link href={`/salons/${encodeURIComponent(salon.id)}`} className="home-tilt flex w-full min-w-0 flex-col gap-4 rounded-3xl border border-black/10 bg-white p-6">
              <span aria-hidden="true" className={`flex size-14 flex-none items-center justify-center rounded-2xl text-2xl font-bold ${tiles[i % tiles.length]}`}>
                {(Array.from(salon.name.trim())[0] ?? '').toUpperCase()}
              </span>
              <span className="flex min-w-0 flex-col gap-1">
                <h3 className="break-words text-[22px] font-bold leading-tight">{salon.name}</h3>
                <span className="text-[16px] text-[#4b4e46]">{formatLocation(salon)}</span>
                <span className="text-[16px] font-semibold">{salon.services.length ? `From ${formatPrice(Math.min(...salon.services.map((service) => service.price)))}` : 'Services not listed yet'}</span>
              </span>
              <span className="mt-auto font-bold text-[#4b5f1a]">View salon →</span>
            </Link>
          </li>
        ))}
      </ul>
      <Link href="/discover" className="tap w-fit font-semibold underline">See all salons →</Link>
    </section>
  );
}

const stepCard = 'home-tilt min-w-0 rounded-3xl border border-black/10 bg-[#faf9f2] p-7';

export function HowItWorks({booking}: {booking: boolean}) {
  return (
    <section className="border-y border-black/10 bg-white">
      <div className="mx-auto flex max-w-[1200px] flex-col gap-12 px-6 py-20">
        <div className="flex max-w-[640px] flex-col gap-3">
          <p className={`${eyebrow} text-[#63752b]`}>HOW IT WORKS</p>
          <h2 className={sectionTitle}>{booking ? 'Three steps from search to chair' : 'Find the right salon'}</h2>
        </div>
        <div className="grid grid-cols-[repeat(auto-fit,minmax(min(100%,280px),1fr))] gap-8 perspective-[1200px]">
          <div className={stepCard}>
            <StepIcon><circle cx="11" cy="11" r="6.5" /><path d="M16 16l5 5" /></StepIcon>
            <h3 className="mt-4 text-[26px] font-bold">1 · Search</h3>
            <p className="mt-2 text-[17px] leading-normal text-[#4b4e46]">By service, city or category.</p>
          </div>
          <div className={stepCard}>
            <StepIcon><circle cx="12" cy="8" r="3.5" /><path d="M5 20c0-3.9 3.1-6 7-6s7 2.1 7 6" /></StepIcon>
            <h3 className="mt-4 text-[26px] font-bold">2 · Choose</h3>
            <p className="mt-2 text-[17px] leading-normal text-[#4b4e46]">{booking ? 'A salon, a stylist and a time that is free.' : 'Compare salons, stylists, services and prices in rupees.'}</p>
          </div>
          {booking && (
            <div className={stepCard}>
              <StepIcon><rect x="4" y="5" width="16" height="15" rx="2.5" /><path d="M4 10h16M9 3v4M15 3v4M9 15l2 2 4-4" /></StepIcon>
              <h3 className="mt-4 text-[26px] font-bold">3 · Book</h3>
              <p className="mt-2 text-[17px] leading-normal text-[#4b4e46]">We hold the slot for two minutes while you confirm, then email you the details.</p>
            </div>
          )}
        </div>
        {!booking && <p className="text-[17px] text-[#4b4e46]">Online booking opens soon.</p>}
      </div>
    </section>
  );
}

const cities = [
  {name: 'Chennai', n: 1, slab: 'home-slab-dark bg-[#20231f] text-[#faf9f2]', label: 'text-(--home-accent-on-dark)', go: 'text-(--home-accent-on-dark)'},
  {name: 'Coimbatore', n: 2, slab: 'home-slab-lime bg-(--home-accent) text-(--home-on-accent)', label: '', go: ''},
  {name: 'Trichy', n: 3, slab: 'home-slab-sage bg-[#e9eccf] text-[#20231f]', label: 'text-[#4b5f1a]', go: ''},
];

export function Cities() {
  return (
    <section id="cities" className={`${wrap} flex flex-col gap-12 py-20`}>
      <div className="flex max-w-[640px] flex-col gap-3">
        <p className={`${eyebrow} text-[#63752b]`}>WHERE WE ARE</p>
        <h2 className={sectionTitle}>Salons in three cities of Tamil Nadu</h2>
      </div>
      <div className="grid grid-cols-[repeat(auto-fit,minmax(min(100%,300px),1fr))] gap-9 perspective-[1100px]">
        {cities.map((city) => (
          <Link key={city.name} href={`/discover?city=${city.name}`} className={`home-slab flex min-h-[230px] min-w-0 flex-col justify-between rounded-[26px] p-7 ${city.slab}`}>
            <span className={`text-sm font-semibold tracking-[0.16em] ${city.label}`}>CITY {city.n}</span>
            <span className="text-[42px] font-bold tracking-tight">{city.name}</span>
            <span className={`font-bold ${city.go}`}>Browse {city.name} salons →</span>
          </Link>
        ))}
      </div>
    </section>
  );
}

const ownerPoints = [
  'Your public page: services, prices and stylists.',
  'Working hours and holidays that stop double bookings.',
  "A calendar and a list of today's appointments, for you and for each stylist.",
  'Your customers and your subscription in one portal.',
];

export function OwnersBand({snow = true}: {snow?: boolean}) {
  return (
    <section id="owners" className="relative bg-[#20231f] text-[#faf9f2]">
      {snow && <Snow color="255, 255, 255" bold />}
      <div className="relative z-10 mx-auto flex max-w-[1200px] flex-wrap items-center gap-14 px-6 py-20">
        <div className="flex min-w-0 flex-[1_1_440px] flex-col gap-6">
          <p className={`${eyebrow} text-(--home-accent-on-dark)`}>FOR SALON OWNERS</p>
          <h2 className="text-[clamp(32px,4.4vw,50px)] font-bold leading-[1.06] tracking-tight">Run your salon from one place.</h2>
          <ul className="m-0 flex list-none flex-col gap-4 p-0">
            {ownerPoints.map((point) => (
              <li key={point} className="flex items-start gap-3.5 text-lg leading-snug"><Check /><span>{point}</span></li>
            ))}
          </ul>
          <div className="flex flex-wrap items-center gap-x-6 gap-y-2">
            <Link href="/partner/login" className="tap inline-block w-fit rounded-full bg-(--home-accent) px-7 py-3.5 text-[17px] font-bold text-(--home-on-accent)">Business portal</Link>
            <Link href="/for-salons" className="tap font-semibold underline">How salons join →</Link>
          </div>
        </div>
        <div className="flex min-w-0 flex-[1_1_420px] justify-center">
          <PortalScene />
        </div>
      </div>
    </section>
  );
}

/**
 * The three sign-in doors, in plain words: customer, salon owner, stylist.
 * The customer card is shown only while customer booking is on, because /login answers 404 when the flag is off.
 */
export function SignInDoors({booking}: {booking: boolean}) {
  return (
    <section id="sign-in" className="border-y border-black/10 bg-[#faf9f2]">
      <div className={`${wrap} flex flex-col gap-10 py-20`}>
        <div className="flex max-w-[640px] flex-col gap-3">
          <p className={`${eyebrow} text-[#63752b]`}>SIGN IN</p>
          <h2 className={sectionTitle}>Which one are you?</h2>
          <p className="text-[18px] leading-relaxed text-[#4b4e46]">Pick the card that describes you, and sign in there.</p>
        </div>
        <div className="grid grid-cols-[repeat(auto-fit,minmax(min(100%,290px),1fr))] gap-8 perspective-[1200px]">
          {booking && (
            <div className="home-tilt flex min-w-0 flex-col gap-3 rounded-3xl border border-black/10 bg-white p-7">
              <span aria-hidden="true" className="flex size-14 flex-none items-center justify-center rounded-2xl bg-[#e9eccf]">
                <svg width="28" height="28" viewBox="0 0 24 24" fill="none" stroke="#20231f" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
                  <circle cx="12" cy="8" r="3.5" /><path d="M5 20c0-3.9 3.1-6 7-6s7 2.1 7 6" />
                </svg>
              </span>
              <h3 className="text-[26px] font-bold leading-tight">I book appointments</h3>
              <p className="text-[17px] leading-normal text-[#4b4e46]">You come to the salon as a customer. Sign in to book a time and to see your appointments.</p>
              <Link href="/login" className="tap mt-auto w-fit rounded-full bg-[#20231f] px-7 py-3 text-[16px] font-bold text-[#faf9f2]">Customer sign in</Link>
              <p className="text-[16px] text-[#4b4e46]">First time here? <Link href="/register" className="tap font-semibold underline">Create an account</Link></p>
            </div>
          )}
          <div className="home-tilt flex min-w-0 flex-col gap-3 rounded-3xl border border-black/10 bg-white p-7">
            <span aria-hidden="true" className="flex size-14 flex-none items-center justify-center rounded-2xl bg-(--home-accent) text-(--home-on-accent)">
              <svg width="28" height="28" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
                <path d="M4 20V10l8-6 8 6v10" /><path d="M9.5 20v-5.5h5V20" />
              </svg>
            </span>
            <h3 className="text-[26px] font-bold leading-tight">I own a salon</h3>
            <p className="text-[17px] leading-normal text-[#4b4e46]">You run the salon. Sign in to the business portal for your services, prices, stylists and bookings.</p>
            <Link href="/partner/login" className="tap mt-auto w-fit rounded-full bg-[#20231f] px-7 py-3 text-[16px] font-bold text-[#faf9f2]">Salon owner sign in</Link>
            <p className="text-[16px] text-[#4b4e46]">Not listed yet? <Link href="/for-salons" className="tap font-semibold underline">How salons join</Link></p>
          </div>
          <div className="home-tilt flex min-w-0 flex-col gap-3 rounded-3xl border border-black/10 bg-white p-7">
            <span aria-hidden="true" className="flex size-14 flex-none items-center justify-center rounded-2xl bg-[#e9eccf]">
              <svg width="28" height="28" viewBox="0 0 24 24" fill="none" stroke="#20231f" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
                <path d="M6.5 4.5l11 11M17.5 4.5l-11 11" /><circle cx="5" cy="18" r="2.2" /><circle cx="19" cy="18" r="2.2" />
              </svg>
            </span>
            <h3 className="text-[26px] font-bold leading-tight">I work as a stylist</h3>
            <p className="text-[17px] leading-normal text-[#4b4e46]">You work at a salon on the platform. Sign in to see your own appointments for the day.</p>
            <Link href="/stylist/login" className="tap mt-auto w-fit rounded-full bg-[#20231f] px-7 py-3 text-[16px] font-bold text-[#faf9f2]">Stylist sign in</Link>
            <p className="text-[16px] text-[#4b4e46]">Your salon owner adds you and emails you an invitation.</p>
          </div>
        </div>
        {!booking && <p className="text-[17px] text-[#4b4e46]">Customer accounts open together with online booking, soon.</p>}
      </div>
    </section>
  );
}

function TrustItem({title, children, icon}: {title: string; children: ReactNode; icon: ReactNode}) {
  return (
    <div className="flex min-w-0 flex-[1_1_260px] items-start gap-3.5">
      <svg width="32" height="32" viewBox="0 0 24 24" fill="none" stroke="#63752b" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true" className="flex-none">{icon}</svg>
      <p className="text-[17px] leading-normal"><strong>{title}</strong> {children}</p>
    </div>
  );
}

export function TrustRow({booking}: {booking: boolean}) {
  return (
    <section className={`${wrap} flex flex-wrap justify-between gap-x-12 gap-y-6 py-16`}>
      <TrustItem title="India time." icon={<><circle cx="12" cy="12" r="8.5" /><path d="M12 7v5l3 2" /></>}>Every time you see is in IST.</TrustItem>
      <TrustItem title="Prices in rupees." icon={<path d="M7 5h10M7 9h10M10 5c4 0 6 1.6 6 4s-2 4-6 4H7l8 6" />}>What you see is what the salon lists.</TrustItem>
      {booking && (
        <TrustItem title="Change of plans?" icon={<><rect x="4" y="5" width="16" height="15" rx="2.5" /><path d="M4 10h16M9 3v4M15 3v4" /></>}>
          Cancel or reschedule from your account, within the salon's notice period.
        </TrustItem>
      )}
    </section>
  );
}

export function Faq({question, children}: {question: string; children: ReactNode}) {
  return (
    <details className="home-faq rounded-2xl border border-black/15 bg-[#faf9f2]">
      <summary className="flex min-h-14 cursor-pointer items-center justify-between gap-4 px-5 text-lg font-semibold">
        {question}
        <span aria-hidden="true" className="home-plus text-[26px] leading-none text-[#63752b]">+</span>
      </summary>
      <p className="px-5 pb-5 text-[17px] leading-relaxed text-[#4b4e46]">{children}</p>
    </details>
  );
}

/** `contact` is the support address from SUPPORT_EMAIL, shown only when the operator has set one. */
export function HomeFaq({booking, contact}: {booking: boolean; contact?: string}) {
  return (
    <section className="border-t border-black/10 bg-white">
      <div className="mx-auto flex max-w-[860px] flex-col gap-8 px-6 py-20">
        <h2 className={sectionTitle}>Questions</h2>
        <div className="flex flex-col gap-3">
          <Faq question="Is it free for customers?">Yes. There is no fee to search{booking ? ' or to book' : ''}.</Faq>
          <Faq question="Which cities?">Chennai, Coimbatore and Trichy, with more to follow.</Faq>
          {booking && <Faq question="How do I cancel or reschedule?">Open My appointments in your account and choose Cancel or Reschedule.</Faq>}
          <Faq question="How does my salon get listed?">
            Salons join by invitation: we create your salon and email you an invitation to set it up, and we approve every salon before it appears.
            {contact && <> To get started, write to <a className="tap font-semibold underline" href={`mailto:${contact}`}>{contact}</a>.</>}
          </Faq>
          {booking && <Faq question="Can I delete my account?">Yes, from your profile page.</Faq>}
        </div>
      </div>
    </section>
  );
}

export function ClosingCta() {
  return (
    <section className={`${wrap} py-20`}>
      <div className="home-cta flex flex-col items-center gap-6 rounded-[32px] bg-(--home-accent) text-(--home-on-accent) px-8 py-14 text-center">
        <h2 className="max-w-[640px] text-[clamp(30px,4.4vw,48px)] font-bold leading-[1.08] tracking-tight">Ready to find your salon?</h2>
        <div className="flex flex-wrap justify-center gap-3.5">
          <Link href="/discover" className="tap inline-block rounded-full bg-[#20231f] px-8 py-3.5 text-[17px] font-bold text-[#faf9f2]">Find a salon</Link>
          <Link href="/partner/login" className="tap inline-block rounded-full border-2 border-(--home-on-accent) px-8 py-3 text-[17px] font-bold text-(--home-on-accent)">Business sign in</Link>
        </div>
      </div>
    </section>
  );
}
