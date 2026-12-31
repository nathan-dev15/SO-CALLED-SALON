import 'server-only';
import {cache} from 'react';
import {cookies} from 'next/headers';
import {notFound} from 'next/navigation';
import {z} from 'zod';
import {backend} from './backend';
// `salon_status` is a stylist's own salon: the backend sends it to nobody else and leaves it out when the salon cannot be
// read. A value this app does not know is dropped instead of failing the whole session, which would sign the stylist out:
// the banner it drives is a notice, not a gate.
export const sessionSchema=z.object({role:z.enum(['SUPER_ADMIN','TENANT_ADMIN','STYLIST','BRANCH','CUSTOMER']),mfa_verified:z.boolean().optional(),display_name:z.string().optional(),must_change_password:z.boolean().optional(),permissions:z.array(z.string()).default([]),salon_status:z.enum(['active','suspended']).nullish().catch(undefined)});
export type Role=z.infer<typeof sessionSchema>['role'];
// A branch login uses the owner portal; its permissions decide which screens it gets.
export const actsAs=(session:string,role:string)=>session===role||(role==='TENANT_ADMIN'&&session==='BRANCH');
export async function validateToken(token:string){try{const res=await backend('SESSION_ENDPOINT',{headers:{Authorization:`Bearer ${token}`}});if(!res.ok)return null;const result=sessionSchema.safeParse(await res.json());return result.success?result.data:null;}catch{return null;}}
export const cookieName='salon_session';
// Cached for one server render, so a layout and its page share one backend call.
export const getSession=cache(async()=>{const token=(await cookies()).get(cookieName)?.value;return token?validateToken(token):null;});
// Call it in every customer page as well as the layout: a layout is not re-run for each page request.
export async function requireCustomer(){const session=await getSession();if(session?.role!=='CUSTOMER')notFound();return session;}
