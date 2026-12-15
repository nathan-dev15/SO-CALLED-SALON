import Link from 'next/link';
import {notFound} from 'next/navigation';
import {getMarketplace} from '../../../features/marketplace/repository';
import {bookingEnabled} from '../../../features/marketplace/flags';
import {Header,Footer,DataNotice,Unavailable} from '../../../features/marketplace/components';
export async function generateMetadata({params}:{params:Promise<{id:string}>}) {
  const {id}=await params;
  const stylist=(await getMarketplace()).salons.flatMap(salon=>salon.stylists).find(item=>item.id===id);
  return stylist?{title:stylist.name}:{};
}
export default async function Page({params,searchParams}:{params:Promise<{id:string}>;searchParams:Promise<{salon?:string}>}){const {id}=await params;const {salon}=await searchParams;const data=await getMarketplace();if(data.error)return <Unavailable retryHref={`/stylists/${encodeURIComponent(id)}${salon?`?salon=${encodeURIComponent(salon)}`:''}`}/>;// Without ?salon= (a typed or shared address), the first salon that lists the stylist is shown.
const s=data.salons.find(x=>(salon===undefined||x.id===salon)&&x.stylists.some(t=>t.id===id));const t=s?.stylists.find(x=>x.id===id);if(!s||!t)notFound();return <><Header/><main className="mx-auto max-w-4xl p-6"><DataNotice {...data}/><Link className="tap" href={`/salons/${s.id}`}>← {s.name}</Link><section className="my-6 rounded-3xl bg-[#e9eccf] p-10"><h1 className="text-4xl font-bold">{t.name}</h1>{t.specialty.trim()&&<p className="my-4">{t.specialty}</p>}{t.bio.trim()&&<p className="mt-4">{t.bio}</p>}</section>{bookingEnabled()&&<p>Live stylist availability will be connected in the booking phase.</p>}</main><Footer/></>}
