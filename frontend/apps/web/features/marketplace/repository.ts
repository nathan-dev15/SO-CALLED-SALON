import 'server-only';
import {cache} from 'react';
import {z} from 'zod';
import {salonSchema,withoutImageAddresses,type ImageKind,type Salon} from './model';
import {backend} from '../../lib/backend';
const sample:Salon[]=[{id:'demo-studio',name:'Demo Style Studio',city:'Chennai',area:'Adyar',description:'Illustrative salon profile for development only.',rating:null,services:[{id:'cut',name:'Haircut',category:'Hair',price:500,minutes:30},{id:'skin',name:'Facial',category:'Skin',price:900,minutes:45}],stylists:[{id:'demo-stylist',name:'Demo Stylist',specialty:'Hair styling',bio:'Illustrative stylist profile.'}]},{id:'demo-spa',name:'Demo Wellness Studio',city:'Thanjavur',area:'Central',description:'Illustrative wellness profile.',rating:null,services:[{id:'spa',name:'Relaxation massage',category:'Spa',price:1200,minutes:60}],stylists:[]}];
/** Validates each record on its own, so one bad record cannot hide the rest. Logs never include record contents. */
function validSalons(body:unknown):Salon[]{
  const records=z.array(z.unknown()).parse(body);
  const salons=records.flatMap((record,index)=>{
    const result=salonSchema.safeParse(record);
    if(result.success)return [withoutImageAddresses(result.data)];
    // Only an id that passes the schema is logged, so a record cannot forge log lines.
    const ref=salonSchema.pick({id:true}).safeParse(record);
    const problems=result.error.issues.slice(0,5).map(issue=>`${issue.path.join('.')||'record'} ${issue.code}`);
    console.warn(`Marketplace record ${index}${ref.success?` (id ${ref.data.id})`:''} skipped: ${problems.join(', ')}`);
    return [];
  });
  // Every record failing means the response itself is wrong: report that rather than "no salons".
  if(records.length&&!salons.length)throw Error('No valid marketplace records');
  return salons;
}
const demoMode=()=>process.env.MARKETPLACE_DEMO==='true'&&process.env.NODE_ENV!=='production';
// Cached for one server render, so a page's title and the page share one backend call.
export const getMarketplace=cache(async():Promise<{salons:Salon[];demo:boolean;error:boolean}>=>{if(demoMode())return {salons:sample,demo:true,error:false};try{const res=await backend('API_MARKETPLACE_PATH');if(!res.ok)throw Error('Marketplace unavailable');return {salons:validSalons(await res.json()),demo:false,error:false};}catch{return {salons:[],demo:false,error:true};}});
const imageAddresses=salonSchema.pick({logo_url:true,banner_url:true});
/**
 * Where one image of a listed salon is stored, or null. For server routes only: the address must not reach the browser.
 * Reads the single salon (`API_MARKETPLACE_PATH` with the id appended), not the whole list.
 */
export async function getSalonImageUrl(id:string,kind:ImageKind):Promise<string|null>{
  if(demoMode()||!salonSchema.shape.id.safeParse(id).success)return null;
  try{
    const response=await backend('API_MARKETPLACE_PATH',{},{},`/${id}`);
    if(!response.ok)return null;
    return imageAddresses.parse(await response.json())[`${kind}_url`]??null;
  }catch{return null;}
}
