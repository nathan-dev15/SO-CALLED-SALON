import 'server-only';
import {cookies} from 'next/headers';import {notFound} from 'next/navigation';import {z} from 'zod';import {backend} from '../../lib/backend';import {cookieName,validateToken} from '../../lib/session';import {moduleFor} from './config';
const row=z.object({id:z.string().min(1),values:z.record(z.string(),z.union([z.string(),z.number(),z.boolean(),z.null()]))});
const event=z.object({id:z.string(),title:z.string(),start:z.iso.datetime({offset:true}),end:z.iso.datetime({offset:true}),stylist_id:z.string(),stylist_name:z.string(),status:z.string()});
const dataSchema=z.object({rows:z.array(row).default([]),metrics:z.array(z.object({label:z.string(),value:z.union([z.string(),z.number()])})).default([]),events:z.array(event).default([]),next_cursor:z.string().nullable().optional()});
export async function authorize(role:string,slug:string,write=false){const mod=moduleFor(role,slug);const token=(await cookies()).get(cookieName)?.value;const session=token?await validateToken(token):null;if(!mod||!token||!session||session.role!==role||(role==='SUPER_ADMIN'&&!session.mfa_verified)||!session.permissions.includes(write?mod.writePermission:mod.permission)||(write&&!mod.editable))notFound();return {mod,token,session};}
export async function readModule(role:string,slug:string,filters:Record<string,string>={}){const {mod,token}=await authorize(role,slug);try{const response=await backend(mod.endpoint,{method:'GET',headers:{Authorization:`Bearer ${token}`}},filters);if(!response.ok)return null;return dataSchema.parse(await response.json());}catch{return null;}}
const recordId=/^[A-Za-z0-9_-]{1,64}$/;
export async function saveModule(role:string,slug:string,id:string|undefined,form:FormData){const {mod,token}=await authorize(role,slug,true);
// Server action arguments are whatever the caller sent, so the declared types are no guarantee.
if(id!==undefined&&(typeof id!=='string'||!recordId.test(id)))return 'Invalid request.';
if(mod.singleton&&id===undefined)return 'This screen has one record. Edit it instead.';
if(!(form instanceof FormData))return 'Invalid request.';
const values:Record<string,string|number>={};for(const field of mod.fields){const raw=form.get(field.name);if(typeof raw!=='string'||!raw.trim()||raw.length>500)return 'Check all fields.';if(field.options&&!field.options.includes(raw))return 'Invalid choice.';if(field.type==='number'){const n=Number(raw);if(!Number.isFinite(n)||n<0||(field.name==='duration_minutes'&&(!Number.isInteger(n)||n===0)))return 'Invalid number.';values[field.name]=n;}else{if(field.type==='email'&&!z.email().safeParse(raw).success)return 'Invalid email.';if(field.type==='date'&&!z.iso.date().safeParse(raw).success)return 'Invalid date.';if(field.type==='time'&&!/^([01]\d|2[0-3]):[0-5]\d$/.test(raw))return 'Invalid time.';values[field.name]=raw.trim();}}
const {start,end}=values;if(typeof start==='string'&&typeof end==='string'&&end<=start)return 'End time must be after start time.';
try{const response=await backend(mod.endpoint,{method:id?'PATCH':'POST',headers:{Authorization:`Bearer ${token}`,'Content-Type':'application/json'},body:JSON.stringify({id,values})});return response.ok?'Saved.':'Request rejected by backend.';}catch{return 'Service unavailable.';}}

