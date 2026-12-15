import {z} from 'zod';
export const categories=['Hair','Skin','Nails','Spa','Grooming'] as const;
export const stylistSchema=z.object({id:z.string().regex(/^[a-zA-Z0-9_-]+$/),name:z.string(),specialty:z.string(),bio:z.string()});
export const salonSchema=z.object({
  id:z.string().regex(/^[a-zA-Z0-9_-]+$/),
  name:z.string(),
  city:z.string(),
  area:z.string(),
  description:z.string(),
  address:z.string().trim().optional().catch(undefined),
  phone:z.string().trim().optional().catch(undefined),
  rating:z.number().min(0).max(5).nullable(),
  services:z.array(z.object({id:z.string(),name:z.string(),category:z.enum(categories),price:z.number().nonnegative(),minutes:z.number().positive()})),
  stylists:z.array(stylistSchema),
});
export type Salon=z.infer<typeof salonSchema>;
export type Filters={q:string;city:string;category:string;sort:string};
/** "Area, City", leaving out whichever is empty. */
export const formatLocation=({area,city}:Pick<Salon,'area'|'city'>)=>[area,city].map(part=>part.trim()).filter(Boolean).join(', ');
export function filterSalons(salons:Salon[],f:Filters){const q=f.q.toLowerCase();const result=salons.filter(s=>(!f.city||s.city.toLowerCase().includes(f.city.toLowerCase()))&&(!f.category||s.services.some(x=>x.category===f.category))&&(!q||[s.name,s.city,s.area,...s.services.map(x=>x.name)].join(' ').toLowerCase().includes(q)));return f.sort==='price'?result.sort((a,b)=>Math.min(...a.services.map(x=>x.price))-Math.min(...b.services.map(x=>x.price))):result;}
