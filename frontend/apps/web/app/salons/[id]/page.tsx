import Link from 'next/link';
import {notFound} from 'next/navigation';
import {getMarketplace} from '../../../features/marketplace/repository';
import {Header,Footer,DataNotice,Unavailable} from '../../../features/marketplace/components';
import {bookingEnabled} from '../../../features/marketplace/flags';
import {formatLocation} from '../../../features/marketplace/model';
import {SalonImage} from '../../../features/marketplace/salon-image';
import {formatPrice} from '../../../lib/format';
import {ShareOnWhatsApp} from '../../../features/marketing/share-on-whatsapp';
import {siteUrl} from '../../../features/marketing/site';

// An unknown salon, or no data, keeps the default title.
export async function generateMetadata({params}:{params:Promise<{id:string}>}) {
  const {id}=await params;
  const salon=(await getMarketplace()).salons.find(item=>item.id===id);
  return salon?{title:salon.name}:{};
}
export default async function Page({params}:{params:Promise<{id:string}>}) {
  const {id}=await params;
  const data=await getMarketplace();
  if(data.error)return <Unavailable retryHref={`/salons/${encodeURIComponent(id)}`}/>;
  const salon=data.salons.find(item=>item.id===id);
  if(!salon)notFound();

  const booking=bookingEnabled();
  // A salon with no services has nothing to book, and the demo catalogue is never bookable.
  const bookable=booking&&!data.demo&&salon.services.length>0;
  const dialNumber=salon.phone?.replace(/[().\s-]/g, '') ?? '';
  const phoneHref=/^\+?\d+$/.test(dialNumber) ? `tel:${dialNumber}` : undefined;

  return <>
    <Header/>
    <main className="mx-auto max-w-5xl px-6">
      <DataNotice {...data}/>
      <Link className="tap" href="/discover">← Discover</Link>
      {salon.has_banner&&<SalonImage salonId={salon.id} kind="banner" className="mt-6 aspect-[3/1] rounded-3xl bg-[#e9eccf]"/>}
      <section className="my-6 rounded-3xl bg-[#20231f] p-10 text-white">
        {salon.has_logo&&<SalonImage salonId={salon.id} kind="logo" className="mb-4 size-20 rounded-2xl"/>}
        <h1 className="text-4xl font-bold">{salon.name}</h1>
        <p>{formatLocation(salon)}</p>
        {salon.description.trim()&&<p className="mt-4">{salon.description}</p>}
        {(salon.address||salon.phone)&&<dl className="mt-4 grid gap-3 break-words">
          {salon.address&&<div>
            <dt className="font-semibold">Address</dt>
            <dd>{salon.address}</dd>
          </div>}
          {salon.phone&&<div>
            <dt className="font-semibold">Phone</dt>
            <dd>{phoneHref
              ? <a className="tap underline" href={phoneHref}>{salon.phone}</a>
              : salon.phone}
            </dd>
          </div>}
        </dl>}
        <div className="mt-6">
          <ShareOnWhatsApp name={salon.name} place={formatLocation(salon)} path={`/salons/${encodeURIComponent(salon.id)}`} site={siteUrl()}/>
        </div>
      </section>
      <h2 className="my-4 text-2xl font-bold">Services and prices</h2>
      {!salon.services.length&&<p className="mb-3">No services are listed yet.</p>}
      {salon.services.map(service=><article key={service.id} className="mb-3 flex justify-between rounded-xl border bg-white p-5 max-md:gap-3">
        <div><strong>{service.name}</strong><p>{service.minutes} min · {service.category}</p></div>
        <strong className="shrink-0 whitespace-nowrap">{formatPrice(service.price)}</strong>
      </article>)}
      {(!booking||salon.services.length>0)&&<p className="my-4 text-sm">{booking?'Live availability is checked during booking.':'Online booking is not open yet.'}</p>}
      {salon.stylists.length>0&&<>
        <h2 className="my-4 text-2xl font-bold">Meet the stylists</h2>
        {salon.stylists.map(stylist=><Link key={stylist.id} href={`/stylists/${stylist.id}?salon=${salon.id}`} className="mb-3 block rounded-xl border bg-white p-5">
          {[stylist.name,stylist.specialty.trim()].filter(Boolean).join(' · ')} →
        </Link>)}
      </>}
      {bookable&&<Link href={`/book/${encodeURIComponent(salon.id)}`} className="mt-6 inline-block rounded-full bg-[#d9f76e] px-6 py-3 font-bold">Book appointment</Link>}
    </main>
    <Footer/>
  </>;
}
