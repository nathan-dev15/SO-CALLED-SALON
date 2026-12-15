import 'server-only';
import {cache} from 'react';
import {cookies} from 'next/headers';
import {z} from 'zod';
import {backend} from './backend';
export const sessionSchema=z.object({role:z.enum(['SUPER_ADMIN','TENANT_ADMIN','STYLIST','CUSTOMER']),mfa_verified:z.boolean().optional(),display_name:z.string().optional(),permissions:z.array(z.string()).default([])});
export type Role=z.infer<typeof sessionSchema>['role'];
export async function validateToken(token:string){try{const res=await backend('SESSION_ENDPOINT',{headers:{Authorization:`Bearer ${token}`}});if(!res.ok)return null;const result=sessionSchema.safeParse(await res.json());return result.success?result.data:null;}catch{return null;}}
export const cookieName='salon_admin_session';
// Cached for one server render, so a page's title and the page share one backend call.
export const getSession=cache(async()=>{const token=(await cookies()).get(cookieName)?.value;return token?validateToken(token):null;});
