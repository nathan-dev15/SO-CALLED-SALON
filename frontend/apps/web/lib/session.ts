import 'server-only';
import {cache} from 'react';
import {cookies} from 'next/headers';
import {notFound} from 'next/navigation';
import {z} from 'zod';
import {backend} from './backend';
export const sessionSchema=z.object({role:z.enum(['SUPER_ADMIN','TENANT_ADMIN','STYLIST','CUSTOMER']),mfa_verified:z.boolean().optional(),display_name:z.string().optional(),permissions:z.array(z.string()).default([])});
export type Role=z.infer<typeof sessionSchema>['role'];
export async function validateToken(token:string){try{const res=await backend('SESSION_ENDPOINT',{headers:{Authorization:`Bearer ${token}`}});if(!res.ok)return null;const result=sessionSchema.safeParse(await res.json());return result.success?result.data:null;}catch{return null;}}
export const cookieName='salon_session';
// Cached for one server render, so a layout and its page share one backend call.
export const getSession=cache(async()=>{const token=(await cookies()).get(cookieName)?.value;return token?validateToken(token):null;});
// Call it in every customer page as well as the layout: a layout is not re-run for each page request.
export async function requireCustomer(){const session=await getSession();if(session?.role!=='CUSTOMER')notFound();return session;}
