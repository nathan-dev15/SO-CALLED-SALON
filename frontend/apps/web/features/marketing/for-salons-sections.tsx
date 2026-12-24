import Link from 'next/link';
import type {ReactNode} from 'react';
import {Check, Faq, PortalScene, eyebrow, sectionTitle, wrap} from './home-sections';

/**
 * The "For salons" page. Only what the owner portal does today is claimed, and joining is by invitation:
 * a salon is created by the platform, the owner accepts an emailed invitation, and the salon is approved before it is listed.
 * The plan is docs/sprints/sprint-08/MARKETING_SITE_PLAN.md.
 */

const gives = [
  {title: 'A public page', text: 'Your salon with its services, prices in rupees and stylists, in the city listings.'},
  {title: 'Services and prices', text: 'Add services under categories, set the time each takes and the price.'},
  {title: 'Stylists and staff', text: 'Each stylist has a profile and a calendar of their own, and staff sign in to their own portal.'},
  {title: 'Hours and holidays', text: 'Working hours, days off and holidays, so nobody is offered a time you cannot serve.'},
  {title: "Today's appointments", text: 'A calendar and a list of the day for the whole salon and for each stylist.'},
  {title: 'Customers and plan', text: 'See who has visited, and manage your salon subscription, in the same portal.'},
];

export function ForSalonsHero({contact}: {contact?: string}) {
  return (
    <section className={`${wrap} flex flex-wrap items-center gap-12 pb-16 pt-6`}>
      <div className="flex min-w-0 flex-[1_1_440px] flex-col gap-6">
        <p className={`${eyebrow} text-[#63752b]`}>FOR SALON OWNERS</p>
        <h1 className="text-[clamp(38px,5.6vw,62px)] font-bold leading-[1.04] tracking-tight">Your salon, on one screen.</h1>
        <p className="max-w-[540px] text-[19px] leading-relaxed text-[#4b4e46]">
          A public page that customers in Chennai, Coimbatore and Trichy can find, and a portal where you and your stylists run the day.
        </p>
        <div className="flex flex-wrap gap-3.5">
          <Link href="/partner/login" className="tap inline-block rounded-full bg-[#20231f] px-8 py-3.5 text-[17px] font-bold text-[#faf9f2]">Business portal</Link>
          {contact && (
            <a href={`mailto:${contact}`} className="tap inline-block rounded-full border-2 border-[#20231f] px-8 py-3 text-[17px] font-bold">Write to us</a>
          )}
        </div>
      </div>
      <div className="flex min-w-0 flex-[1_1_420px] justify-center">
        <PortalScene />
      </div>
    </section>
  );
}

export function WhatYouGet() {
  return (
    <section className="border-y border-black/10 bg-white">
      <div className="mx-auto flex max-w-[1200px] flex-col gap-12 px-6 py-20">
        <div className="flex max-w-[640px] flex-col gap-3">
          <p className={`${eyebrow} text-[#63752b]`}>WHAT YOU GET</p>
          <h2 className={sectionTitle}>Everything the front desk needs</h2>
        </div>
        <ul className="m-0 grid list-none gap-8 p-0 sm:grid-cols-2 lg:grid-cols-3">
          {gives.map((item) => (
            <li key={item.title} className="home-tilt flex flex-col gap-2 rounded-3xl border border-black/10 bg-[#faf9f2] p-7">
              <h3 className="text-[24px] font-bold">{item.title}</h3>
              <p className="text-[17px] leading-normal text-[#4b4e46]">{item.text}</p>
            </li>
          ))}
        </ul>
      </div>
    </section>
  );
}

const joinSteps: {title: string; text: ReactNode}[] = [
  {title: 'We set up your salon', text: 'We create your salon and email an invitation to the owner.'},
  {title: 'You open the invitation', text: 'Choose a password and sign in to the business portal.'},
  {title: 'You fill in the details', text: 'Services, prices, stylists, working hours and holidays.'},
  {title: 'We approve it', text: 'Every salon is checked before it appears to customers.'},
];

export function HowSalonsJoin() {
  return (
    <section className={`${wrap} flex flex-col gap-12 py-20`}>
      <div className="flex max-w-[640px] flex-col gap-3">
        <p className={`${eyebrow} text-[#63752b]`}>HOW IT WORKS</p>
        <h2 className={sectionTitle}>Four steps from invitation to listed</h2>
      </div>
      <ol className="m-0 grid list-none grid-cols-[repeat(auto-fit,minmax(min(100%,240px),1fr))] gap-8 p-0 perspective-[1200px]">
        {joinSteps.map((step, i) => (
          <li key={step.title} className="home-slab home-slab-sage flex min-h-[210px] min-w-0 flex-col gap-2 rounded-[26px] bg-[#e9eccf] p-7">
            <span className="text-5xl font-bold leading-none text-[#4b5f1a]" aria-hidden="true">{i + 1}</span>
            <h3 className="mt-2 text-[22px] font-bold">{step.title}</h3>
            <p className="text-[17px] leading-normal text-[#20231f]">{step.text}</p>
          </li>
        ))}
      </ol>
    </section>
  );
}

export function SalonFaq({booking, contact}: {booking: boolean; contact?: string}) {
  return (
    <section className="border-t border-black/10 bg-white">
      <div className="mx-auto flex max-w-[860px] flex-col gap-8 px-6 py-20">
        <h2 className={sectionTitle}>Questions from salon owners</h2>
        <div className="flex flex-col gap-3">
          <Faq question="Can I sign up on my own?">
            Not yet. Salons join by invitation, so that every salon on the site has been checked.
            {contact && <> To ask for one, write to <a className="tap font-semibold underline" href={`mailto:${contact}`}>{contact}</a>.</>}
          </Faq>
          <Faq question="Which cities can I list in?">Chennai, Coimbatore and Trichy to begin with.</Faq>
          <Faq question="Do my stylists need their own login?">Yes. Each stylist signs in to their own portal and sees only their own calendar and appointments.</Faq>
          <Faq question={booking ? 'Can customers book online?' : 'When can customers book online?'}>
            {booking ? 'Yes. Customers pick a free time on your public page, and the slot is held for two minutes while they confirm.' : 'Online booking opens soon. Until then your public page shows your services, prices and stylists.'}
          </Faq>
        </div>
      </div>
    </section>
  );
}

export function SalonsClosing({contact}: {contact?: string}) {
  return (
    <section className={`${wrap} py-20`}>
      <div className="home-cta flex flex-col items-center gap-6 rounded-[32px] bg-[#d9f76e] px-8 py-14 text-center">
        <h2 className="max-w-[640px] text-[clamp(30px,4.4vw,48px)] font-bold leading-[1.08] tracking-tight">Already invited? Sign in and set up your salon.</h2>
        <ul className="m-0 flex list-none flex-wrap justify-center gap-x-8 gap-y-2 p-0 text-[17px]">
          <li className="flex items-center gap-2"><Check tone="text-[#20231f]" />Prices in rupees</li>
          <li className="flex items-center gap-2"><Check tone="text-[#20231f]" />Times in IST</li>
        </ul>
        <div className="flex flex-wrap justify-center gap-3.5">
          <Link href="/partner/login" className="tap inline-block rounded-full bg-[#20231f] px-8 py-3.5 text-[17px] font-bold text-[#faf9f2]">Sign in to the business portal</Link>
          {contact && <a href={`mailto:${contact}`} className="tap inline-block rounded-full border-2 border-[#20231f] px-8 py-3 text-[17px] font-bold text-[#20231f]">Write to us</a>}
        </div>
      </div>
    </section>
  );
}
