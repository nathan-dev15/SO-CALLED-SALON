import 'server-only';
import {cookies} from 'next/headers';import {notFound} from 'next/navigation';import {z} from 'zod';import {backend} from '../../lib/backend';import {cookieName,getSession} from '../../lib/session';import {moduleFor} from './config';import {adaptAdminResponse} from './adapt';
const row=z.object({id:z.string().min(1),values:z.record(z.string(),z.union([z.string(),z.number(),z.boolean(),z.null()]))});
const event=z.object({id:z.string(),title:z.string(),start:z.iso.datetime({offset:true}),end:z.iso.datetime({offset:true}),stylist_id:z.string(),stylist_name:z.string(),status:z.string()});
const dataSchema=z.object({rows:z.array(row).default([]),metrics:z.array(z.object({label:z.string(),value:z.union([z.string(),z.number()])})).default([]),events:z.array(event).default([]),next_cursor:z.string().nullable().optional(),total:z.number().int().nonnegative().optional()});
export async function authorize(role:string,slug:string,write=false){const mod=moduleFor(role,slug);const token=(await cookies()).get(cookieName)?.value;const session=token?await getSession():null;if(!mod||!token||!session||session.role!==role||(role==='SUPER_ADMIN'&&!session.mfa_verified)||!session.permissions.includes(write?mod.writePermission:mod.permission)||(write&&!mod.editable))notFound();return {mod,token,session};}
export async function readModule(role:string,slug:string,filters:Record<string,string>={}){const {mod,token}=await authorize(role,slug);try{const response=await backend(mod.endpoint,{method:'GET',headers:{Authorization:`Bearer ${token}`}},filters);if(!response.ok)return null;return dataSchema.parse(adaptAdminResponse(slug,await response.json()));}catch{return null;}}
// The dashboard overview (S09-05): the five KPI counts, plus the 30-day report rows reused for the trend.
const overviewSchema=z.object({salons_pending:z.number().int().nonnegative(),salons_active:z.number().int().nonnegative(),salons_suspended:z.number().int().nonnegative(),total_customers:z.number().int().nonnegative(),bookings_last_30_days:z.number().int().nonnegative()});
export type OverviewCounts=z.infer<typeof overviewSchema>;
const trendRow=z.object({values:z.object({period:z.string(),bookings:z.number()})});
const reportsSchema=z.object({rows:z.array(trendRow).default([])});
export type Overview={counts:OverviewCounts|null;trend:{label:string;value:number}[]};
/** Counts come from the dashboard route; the trend reuses the reports route. Either may be refused on its own
    permission or rate limit, so each is read independently: a missing trend never blanks the KPI cards. */
export async function readOverview(role:string):Promise<Overview>{
  const {token}=await authorize(role,'dashboard');
  const get=(endpoint:string)=>backend(endpoint,{method:'GET',headers:{Authorization:`Bearer ${token}`}});
  let counts:OverviewCounts|null=null;
  try{const response=await get('SUPER_ADMIN_DASHBOARD_PATH');if(response.ok){const parsed=overviewSchema.safeParse(await response.json());counts=parsed.success?parsed.data:null;}}catch{counts=null;}
  let trend:{label:string;value:number}[]=[];
  try{const response=await get('SUPER_ADMIN_REPORTS_PATH');if(response.ok){const parsed=reportsSchema.safeParse(await response.json());if(parsed.success)trend=parsed.data.rows.map(row=>({label:row.values.period,value:row.values.bookings}));}}catch{trend=[];}
  return {counts,trend};
}
// Platform settings, read apart from readModule so a missing `platform` row (404) is told from a backend outage
// (UX plan §3.9): the first needs a database fix, the second is transient.
export type SettingsRead={state:'ok'|'missing'|'error';row:{id:string;values:Record<string,string|number|boolean|null>}|null};
export async function readSettings(role:string):Promise<SettingsRead>{
  const {token}=await authorize(role,'settings');
  try{
    const response=await backend('SUPER_ADMIN_SETTINGS_PATH',{method:'GET',headers:{Authorization:`Bearer ${token}`}});
    if(response.status===404)return {state:'missing',row:null};
    if(!response.ok)return {state:'error',row:null};
    const parsed=dataSchema.safeParse(await response.json());
    if(!parsed.success)return {state:'error',row:null};
    return {state:'ok',row:parsed.data.rows[0]??null};
  }catch{return {state:'error',row:null};}
}
// Whole-number fields that must be at least 1, with the upper bound the UI and help text promise (1–60, 1–20).
const integerMax:Record<string,number>={booking_hold_minutes:60,max_sessions:20};
export async function saveModule(role:string,slug:string,id:string|undefined,form:FormData){const {mod,token}=await authorize(role,slug,true);const values:Record<string,string|number>={};for(const field of mod.fields){const raw=form.get(field.name);if(typeof raw!=='string'||!raw.trim()||raw.length>500)return 'Check all fields.';if(field.options&&!field.options.includes(raw))return 'Invalid choice.';if(field.type==='number'){const n=Number(raw);const whole=field.name==='duration_minutes'||Object.hasOwn(integerMax,field.name);const max=Object.hasOwn(integerMax,field.name)?integerMax[field.name]:undefined;if(!Number.isFinite(n)||n<0||(whole&&(!Number.isInteger(n)||n===0))||(max!==undefined&&n>max))return 'Invalid number.';values[field.name]=n;}else{if(field.type==='uuid'&&!z.uuid().safeParse(raw).success)return 'Invalid identifier.';if(field.type==='email'&&!z.email().safeParse(raw).success)return 'Invalid email.';if(field.type==='date'&&!z.iso.date().safeParse(raw).success)return 'Invalid date.';if(field.type==='time'&&!/^([01]\d|2[0-3]):[0-5]\d$/.test(raw))return 'Invalid time.';values[field.name]=raw.trim();}}try{const response=await backend(mod.endpoint,{method:id?'PATCH':'POST',headers:{Authorization:`Bearer ${token}`,'Content-Type':'application/json'},body:JSON.stringify({id,values})});return response.ok?'Saved.':'Request rejected by backend.';}catch{return 'Service unavailable.';}}

