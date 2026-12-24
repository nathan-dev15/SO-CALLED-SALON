import type {Metadata} from 'next';
import {Footer, Header} from '../../features/marketplace/components';
import {bookingEnabled} from '../../features/marketplace/flags';
import {supportEmail} from '../../features/marketing/contact';
import {ForSalonsHero, HowSalonsJoin, SalonFaq, SalonsClosing, WhatYouGet} from '../../features/marketing/for-salons-sections';

export const metadata: Metadata = {
  title: 'For salon owners',
  description: 'List your salon in Chennai, Coimbatore or Trichy: a public page, your services and prices in rupees, your stylists and their calendars, in one portal.',
};

export default function ForSalons() {
  const booking = bookingEnabled();
  const contact = supportEmail();
  return (
    <>
      <Header />
      <main className="overflow-x-clip">
        <ForSalonsHero contact={contact} />
        <WhatYouGet />
        <HowSalonsJoin />
        <SalonFaq booking={booking} contact={contact} />
        <SalonsClosing contact={contact} />
      </main>
      <Footer />
    </>
  );
}
