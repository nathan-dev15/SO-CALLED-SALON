import {z} from 'zod';
/** The home page's shortcuts. The Super Admin can add categories, so a service may be in any other. */
export const categories=['Hair','Skin','Nails','Spa','Grooming'] as const;
export const stylistSchema=z.object({id:z.string().regex(/^[a-zA-Z0-9_-]+$/),name:z.string(),specialty:z.string(),bio:z.string()});
/** Text or null; an API that leaves it out, or a malformed value, means no image and never drops the salon. */
const imageUrl=z.url({protocol:/^https?$/}).nullish().catch(null);
export const salonSchema=z.object({
  id:z.string().regex(/^[a-zA-Z0-9_-]+$/),
  name:z.string(),
  city:z.string(),
  area:z.string(),
  description:z.string(),
  address:z.string().trim().optional().catch(undefined),
  phone:z.string().trim().optional().catch(undefined),
  logo_url:imageUrl,
  banner_url:imageUrl,
  rating:z.number().min(0).max(5).nullable(),
  services:z.array(z.object({id:z.string(),name:z.string(),category:z.string(),price:z.number().nonnegative(),minutes:z.number().positive()})),
  stylists:z.array(stylistSchema),
});
type SalonRecord=z.infer<typeof salonSchema>;
export const imageKinds=['logo','banner'] as const;
export type ImageKind=(typeof imageKinds)[number];
/** What pages receive: which images exist, not where they are stored. Props of client components end up in the page HTML. */
export type Salon=Omit<SalonRecord,'logo_url'|'banner_url'>&{has_logo?:true;has_banner?:true};
export const withoutImageAddresses=({logo_url,banner_url,...salon}:SalonRecord):Salon=>({...salon,...(logo_url&&{has_logo:true}),...(banner_url&&{has_banner:true})});
export type Filters={q:string;city:string;category:string;sort:string};
/** "Area, City", leaving out whichever is empty. */
export const formatLocation=({area,city}:Pick<Salon,'area'|'city'>)=>[area,city].map(part=>part.trim()).filter(Boolean).join(', ');
export function filterSalons(salons:Salon[],f:Filters){const q=f.q.toLowerCase();const result=salons.filter(s=>(!f.city||s.city.toLowerCase().includes(f.city.toLowerCase()))&&(!f.category||s.services.some(x=>x.category===f.category))&&(!q||[s.name,s.city,s.area,...s.services.map(x=>x.name)].join(' ').toLowerCase().includes(q)));return f.sort==='price'?result.sort((a,b)=>Math.min(...a.services.map(x=>x.price))-Math.min(...b.services.map(x=>x.price))):result;}
/** Every category with a listed service, for the filter. */
export const listedCategories=(salons:Salon[])=>[...new Set(salons.flatMap(s=>s.services.map(x=>x.category)))].sort((a,b)=>a.localeCompare(b));
